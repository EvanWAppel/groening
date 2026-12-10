"""TDD for the pure warehouse-build helpers ported from Elvis."""

import concurrent.futures
import datetime
import io
import itertools
import math
import threading
import zipfile

import duckdb
import pandas as pd
import pytest

import build_warehouse
import city_config as cfg
from build_warehouse import (
    _centroid,
    _collect_window,
    _epoch_to_date,
    _inspection_windows,
    _months_ago,
    _paginate,
    _parse_gtfs,
    _parse_usgs_daily,
    _raw_row_counts,
    _search_body,
    _split_window,
    _webmerc_to_wgs84,
    collect_build_metadata,
    fetch_inspections,
)

# ArcGIS epoch-millisecond timestamp for 1996-01-30 (matches a real permit row).
ISSUE_MS_1996 = 822960000000


class TestCentroid:
    def test_none_geometry_returns_none_pair(self):
        assert _centroid(None) == (None, None)

    def test_empty_dict_returns_none_pair(self):
        assert _centroid({}) == (None, None)

    def test_point_returns_x_y(self, point_geom):
        assert _centroid(point_geom) == (-122.664, 45.589)

    def test_polygon_returns_ring_vertex_average(self, polygon_geom):
        lon, lat = _centroid(polygon_geom)
        # Closing duplicate vertex is dropped, so the average is over 4 corners.
        assert lon is not None and lat is not None
        assert math.isclose(lon, 1.0)
        assert math.isclose(lat, 1.0)


class TestEpochToDate:
    def test_none_returns_none(self):
        assert _epoch_to_date(None) is None

    def test_nan_returns_none(self):
        assert _epoch_to_date(float("nan")) is None

    def test_pre_1990_sentinel_returns_none(self):
        # Epoch 0 = 1970-01-01, below the 1990 "no date" cutoff.
        assert _epoch_to_date(0) is None

    def test_valid_epoch_ms_returns_iso_date(self):
        result = _epoch_to_date(ISSUE_MS_1996)
        assert result == "1996-01-30"
        # Round-trips through pandas cleanly.
        assert pd.to_datetime(result).year == 1996


class TestWebMercToWgs84:
    def test_origin_maps_to_null_island(self):
        lon, lat = _webmerc_to_wgs84(0.0, 0.0)
        assert math.isclose(lon, 0.0, abs_tol=1e-9)
        assert math.isclose(lat, 0.0, abs_tol=1e-9)

    def test_portland_str_sample_reprojects_to_central_portland(self):
        # Verbatim web_merc_x/y from a real ASTR report record.
        lon, lat = _webmerc_to_wgs84(-13653311.461585829, 5706443.927988703)
        assert math.isclose(lon, -122.64978, abs_tol=1e-4)
        assert math.isclose(lat, 45.53689, abs_tol=1e-4)


class TestParseUsgsDaily:
    def test_extracts_points_and_drops_sentinel_and_nulls(self, usgs_daily_features):
        df = _parse_usgs_daily(usgs_daily_features)
        # The -999999 gap row and the null row are dropped, leaving 2 real points.
        assert list(df["date"]) == ["1972-10-01", "2026-07-01"]
        assert list(df["discharge_cfs"]) == [16400.0, 7790.0]
        assert list(df["provisional"]) == [False, True]

    def test_raises_when_no_features(self):
        with pytest.raises(ValueError, match="no daily values"):
            _parse_usgs_daily([])

    def test_raises_without_approval_status(self):
        # The provisional flag depends on it; don't silently mark every day approved.
        with pytest.raises(KeyError, match="approval_status"):
            _parse_usgs_daily([{"properties": {"time": "2026-07-01", "value": "1"}}])


class TestFetchWillamette:
    """Legacy NWIS dv stopped answering 2026-11-28; the gauge reads the OGC API."""

    def test_url_targets_the_ogc_daily_mean(self):
        url = cfg.USGS_DAILY_URL.format(end="2026-12-10")
        assert url.startswith(
            "https://api.waterdata.usgs.gov/ogcapi/v0/collections/daily/items?f=json"
        )
        assert "monitoring_location_id=USGS-14211720" in url
        assert "parameter_code=00060" in url
        assert "statistic_id=00003" in url
        assert "time=1972-10-01/2026-12-10" in url
        assert "approval_status" in url

    def test_follows_next_links(self, monkeypatch, usgs_daily_features):
        pages = {
            "first": {"features": usgs_daily_features[:1], "links": [{"rel": "next", "href": "second"}]},
            "second": {"features": usgs_daily_features[1:], "links": []},
        }
        monkeypatch.setattr(cfg, "USGS_DAILY_URL", "first")
        monkeypatch.setattr(build_warehouse, "_get_json", lambda url, *a, **k: pages[url])
        df = build_warehouse.fetch_willamette()
        assert list(df["date"]) == ["1972-10-01", "2026-07-01"]

    def test_raises_on_repeated_next_link(self, monkeypatch, usgs_daily_features):
        page = {"features": usgs_daily_features, "links": [{"rel": "next", "href": "first"}]}
        monkeypatch.setattr(cfg, "USGS_DAILY_URL", "first")
        monkeypatch.setattr(build_warehouse, "_get_json", lambda url, *a, **k: page)
        with pytest.raises(RuntimeError, match="repeated next link"):
            build_warehouse.fetch_willamette()


# --------------------------------------------------------------------------- #
# Restaurant inspections (MyHealthDepartment searchInspections API)            #
#                                                                              #
# The API date-filters, caps a single query at ~225 rows, and pages 25 at a   #
# time — so the fetcher tiles a rolling window into date ranges and splits any #
# range that overflows the cap. These helpers are the pure/testable core.     #
# --------------------------------------------------------------------------- #
def _fake_rows(n: int, prefix: str) -> list[dict]:
    return [{"inspectionID": f"{prefix}-{i}"} for i in range(n)]


class TestMonthsAgo:
    def test_subtracts_months(self):
        assert _months_ago(datetime.date(2026, 8, 12), 6) == datetime.date(2026, 2, 12)

    def test_wraps_year(self):
        assert _months_ago(datetime.date(2026, 2, 12), 6) == datetime.date(2025, 8, 12)

    def test_clamps_day_to_shorter_month(self):
        # Aug 31 - 6 months -> Feb 28 (2026 is not a leap year).
        assert _months_ago(datetime.date(2026, 8, 31), 6) == datetime.date(2026, 2, 28)


class TestInspectionWindows:
    def test_covers_rolling_window_edges(self):
        wins = _inspection_windows(datetime.date(2026, 8, 12), 6, 7)
        assert wins[0][0] == "2026-02-12"
        assert wins[-1][1] == "2026-08-12"

    def test_windows_are_contiguous_and_bounded(self):
        wins = _inspection_windows(datetime.date(2026, 8, 12), 6, 7)
        for start, end in wins:
            span = datetime.date.fromisoformat(end) - datetime.date.fromisoformat(start)
            assert 1 <= span.days + 1 <= 7
        for prev, nxt in itertools.pairwise(wins):
            prev_end = datetime.date.fromisoformat(prev[1])
            next_start = datetime.date.fromisoformat(nxt[0])
            assert next_start == prev_end + datetime.timedelta(days=1)


class TestSplitWindow:
    def test_halves_contiguously(self):
        left, right = _split_window("2026-02-12", "2026-02-18")
        assert left[0] == "2026-02-12"
        assert right[1] == "2026-02-18"
        left_end = datetime.date.fromisoformat(left[1])
        right_start = datetime.date.fromisoformat(right[0])
        assert right_start == left_end + datetime.timedelta(days=1)

    def test_two_day_window_splits_into_single_days(self):
        assert _split_window("2026-02-12", "2026-02-13") == (
            ("2026-02-12", "2026-02-12"),
            ("2026-02-13", "2026-02-13"),
        )


class TestSearchBody:
    def test_builds_search_inspections_payload(self):
        body = _search_body("multco-eh", "2026-02-12 to 2026-02-18", 50, 25)
        assert body["task"] == "searchInspections"
        assert body["data"]["path"] == "multco-eh"
        assert body["data"]["filters"]["date"] == "2026-02-12 to 2026-02-18"
        assert body["data"]["start"] == 50
        assert body["data"]["count"] == 25
        assert body["data"]["searchStr"] == ""


class TestPaginate:
    def test_stops_on_short_final_page(self):
        pages = [_fake_rows(25, "a"), _fake_rows(10, "b")]
        seen_starts = []

        def post(body):
            i = body["data"]["start"] // 25
            seen_starts.append(body["data"]["start"])
            return pages[i]

        rows, truncated = _paginate(post, "p", "d")
        assert len(rows) == 35
        assert truncated is False
        assert seen_starts == [0, 25]

    def test_empty_first_page_is_not_truncated(self):
        rows, truncated = _paginate(lambda body: [], "p", "d")
        assert rows == []
        assert truncated is False

    def test_error_object_terminates_cleanly(self):
        rows, truncated = _paginate(lambda body: {"err": True, "msg": "bad request"}, "p", "d")
        assert rows == []
        assert truncated is False

    def test_dedupes_by_inspection_id(self):
        page = _fake_rows(25, "dup")  # identical ids every page

        rows, truncated = _paginate(lambda body: page, "p", "d")
        assert len(rows) == 25  # 25 unique despite many full pages
        assert truncated is True  # full pages all the way to the cap

    def test_flags_truncation_at_cap(self):
        # Every page is full and unique -> the window exceeds the server cap.
        def post(body):
            return _fake_rows(25, f"s{body['data']['start']}")

        rows, truncated = _paginate(post, "p", "d")
        assert truncated is True
        assert len(rows) == 25 * 9  # offsets 0..200 => 9 pages before the 225 cap


class TestCollectWindow:
    def test_returns_rows_without_splitting_when_small(self):
        def post(body):
            return _fake_rows(10, "ok") if body["data"]["start"] == 0 else []

        rows = _collect_window(post, "p", "2026-02-12", "2026-02-18")
        assert len(rows) == 10

    def test_splits_busy_window_down_to_single_days(self):
        # Multi-day ranges overflow (always-full pages); single days return 5 rows.
        def post(body):
            start, end = body["data"]["filters"]["date"].split(" to ")
            offset = body["data"]["start"]
            if start == end:
                return _fake_rows(5, start) if offset == 0 else []
            return _fake_rows(25, f"{start}-{offset}")  # busy -> truncated

        rows = _collect_window(post, "p", "2026-02-12", "2026-02-14")
        ids = {r["inspectionID"] for r in rows}
        assert len(ids) == 15  # 3 single days x 5 rows each

    def test_single_day_overflow_is_accepted_not_infinite(self):
        def post(body):
            return _fake_rows(25, f"s{body['data']['start']}")  # always full

        rows = _collect_window(post, "p", "2026-02-12", "2026-02-12")
        assert len(rows) == 225  # capped and accepted; recursion terminates


_GTFS_FIXTURE_MEMBERS = {
    "transit_routes": ("routes.txt", ["route_id", "route_short_name", "route_type"]),
    "transit_stops": ("stops.txt", ["stop_id", "stop_lat", "stop_lon"]),
}


class TestParseGtfs:
    """GTFS is a zip of CSVs; the parser pulls selected columns from named members."""

    def _zip(self) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            # utf-8-sig: real feeds ship a BOM on the header, which must not corrupt
            # the first column name.
            z.writestr(
                "routes.txt",
                "﻿route_id,route_short_name,route_type,route_url\n"
                "100,72,3,http://x\n200,MAX,0,http://y\n",
            )
            z.writestr("stops.txt", "stop_id,stop_lat,stop_lon\nS1,45.5,-122.6\n")
        return buf.getvalue()

    def test_extracts_selected_columns_in_requested_order(self):
        out = _parse_gtfs(self._zip(), _GTFS_FIXTURE_MEMBERS)
        assert set(out) == {"transit_routes", "transit_stops"}
        assert list(out["transit_routes"].columns) == ["route_id", "route_short_name", "route_type"]

    def test_reads_all_rows_and_strips_bom(self):
        out = _parse_gtfs(self._zip(), _GTFS_FIXTURE_MEMBERS)
        assert len(out["transit_routes"]) == 2
        # BOM stripped -> the id column is addressable by its plain name.
        assert list(out["transit_routes"]["route_id"]) == ["100", "200"]

    def test_ids_stay_strings_to_preserve_leading_zeros(self):
        out = _parse_gtfs(self._zip(), _GTFS_FIXTURE_MEMBERS)
        assert out["transit_stops"]["stop_id"].tolist() == ["S1"]
        # Values stay strings (not coerced to ints), regardless of pandas' backend.
        assert out["transit_routes"]["route_type"].tolist() == ["3", "0"]
        assert all(isinstance(v, str) for v in out["transit_routes"]["route_id"])


class TestCollectBuildMetadata:
    """The build stamps one provenance row per loaded raw table, so the app can
    show "Data as of <date> · N sources · M rows" from a mart, not guesswork."""

    BUILT = datetime.datetime(2026, 9, 26, 14, 30, tzinfo=datetime.UTC)

    def test_one_row_per_table_with_shared_timestamp(self):
        df = collect_build_metadata({"parks": 316, "trees": 25734}, self.BUILT)
        assert len(df) == 2
        assert set(df["table_name"]) == {"parks", "trees"}
        assert list(df["built_at"].unique()) == [self.BUILT.isoformat()]

    def test_rows_are_sorted_by_table_for_determinism(self):
        df = collect_build_metadata({"trees": 1, "air_quality": 2, "parks": 3}, self.BUILT)
        assert list(df["table_name"]) == ["air_quality", "parks", "trees"]

    def test_row_counts_are_integers(self):
        df = collect_build_metadata({"parks": 316}, self.BUILT)
        assert df["row_count"].tolist() == [316]
        assert df["row_count"].dtype.kind == "i"

    def test_totals_reconstruct_the_banner_numbers(self):
        df = collect_build_metadata({"parks": 316, "trees": 25734, "ugb": 1}, self.BUILT)
        # The mart aggregates exactly these into the "N sources · M rows" banner.
        assert len(df) == 3
        assert int(df["row_count"].sum()) == 26051


class TestRawRowCounts:
    def test_previous_builds_metadata_is_not_counted_as_a_source(self):
        # Rebuilding over an existing portland.duckdb leaves the last build's
        # raw.build_metadata in place; counting it broke the Sources page (EA-213).
        con = duckdb.connect()
        con.execute("create schema raw")
        con.execute("create table raw.parks as select 1 as id")
        con.execute("create table raw.build_metadata as select 'parks' as table_name")
        assert _raw_row_counts(con) == {"parks": 1}


class TestInspectionsLiveFetch:
    """The MyHealthDepartment API 403s datacenter IPs, so on Railway the live pull
    always fails. Since 2026-10-24 the shared last-good-snapshot fallback
    (fetch_or_snapshot, tests/test_snapshot_fallback.py) catches that; the fetcher
    itself just raises, like every other topic's."""

    def test_blocked_live_pull_raises_for_the_shared_fallback(self, monkeypatch):
        def blocked(body):
            raise RuntimeError("inspections POST failed after 4 attempts")

        monkeypatch.setattr(build_warehouse, "_post_inspections", blocked)
        with pytest.raises(RuntimeError, match="after 4 attempts"):
            fetch_inspections()

    def test_one_off_snapshot_helpers_are_gone(self):
        """One fallback mechanism, not two: the older inspections-only one is retired."""
        for name in (
            "INSPECTIONS_SNAPSHOT",
            "_load_inspections_snapshot",
            "_dump_inspections_snapshot",
            "_fetch_inspections_live",
        ):
            assert not hasattr(build_warehouse, name), name

    def test_first_failure_cancels_remaining_windows(self, monkeypatch):
        """A blocked API fails every window the same way; the live pull must bail
        after the first failure rather than grind all ~60 windows through retries.

        Deterministic: only the first POST fails at once; every later POST blocks
        until the pool shuts down (i.e. after the cancel loop has run), so no
        window can slip through while the main thread is still submitting or
        cancelling, however loaded the machine is. Without the cancel, releasing
        the gate would let every remaining window hit the API.
        """
        calls = 0
        lock = threading.Lock()
        release = threading.Event()

        def gated_blocked_post(body):
            nonlocal calls
            with lock:
                calls += 1
                first = calls == 1
            if not first:
                # Safety valve so a regression fails the assertion, never hangs.
                release.wait(timeout=30)
            raise RuntimeError("inspections POST failed after 4 attempts")

        real_shutdown = concurrent.futures.ThreadPoolExecutor.shutdown

        def release_then_shutdown(self, *args, **kwargs):
            release.set()
            return real_shutdown(self, *args, **kwargs)

        monkeypatch.setattr(build_warehouse, "_post_inspections", gated_blocked_post)
        monkeypatch.setattr(
            concurrent.futures.ThreadPoolExecutor, "shutdown", release_then_shutdown
        )
        n_windows = len(_inspection_windows(datetime.date(2026, 8, 16), 6, 3))
        assert n_windows > 20  # enough windows that fanning through all would be slow

        with pytest.raises(RuntimeError):
            fetch_inspections()

        # Only windows already running when the first failure landed reach the
        # API: the failed one, plus at most one in flight per pool worker.
        assert calls <= cfg.INSPECTIONS_CONCURRENCY + 1
        assert calls < n_windows


class TestFetchLayerLocalTime:
    """ArcGIS dates arrive as UTC epoch ms; fetch_layer emits Portland wall time.

    Staging treats ``YYYY-MM-DD HH:MM:SS`` as local time, so a naive-UTC string
    shifted evening reports into the next day / month (TASKS E7b-followups (1)).
    """

    @staticmethod
    def _fetch(monkeypatch, epoch_ms: list[int | None]) -> pd.DataFrame:
        meta = {
            "maxRecordCount": 1000,
            "fields": [{"name": "CreatedAt", "type": "esriFieldTypeDate"}],
        }
        page = {"features": [{"attributes": {"CreatedAt": ms}} for ms in epoch_ms]}
        monkeypatch.setattr(
            build_warehouse,
            "_get_json",
            lambda url, ctx=None: meta if url.endswith("?f=json") else page,
        )
        return build_warehouse.fetch_layer("https://example.test/MapServer/0")

    @staticmethod
    def _ms(iso_utc: str) -> int:
        dt = datetime.datetime.fromisoformat(iso_utc).replace(tzinfo=datetime.UTC)
        return int(dt.timestamp() * 1000)

    def test_config_names_portland_time(self):
        assert cfg.LOCAL_TZ == "America/Los_Angeles"

    def test_winter_evening_stays_on_its_local_day_and_month(self, monkeypatch):
        # 2024-02-01 03:30 UTC is 2024-01-31 19:30 PST (UTC-8).
        out = self._fetch(monkeypatch, [self._ms("2024-02-01 03:30:00")])
        assert out["CreatedAt"].tolist() == ["2024-01-31 19:30:00"]

    def test_summer_uses_daylight_time(self, monkeypatch):
        # 2024-07-01 12:00 UTC is 2024-07-01 05:00 PDT (UTC-7).
        out = self._fetch(monkeypatch, [self._ms("2024-07-01 12:00:00")])
        assert out["CreatedAt"].tolist() == ["2024-07-01 05:00:00"]

    def test_missing_date_stays_missing(self, monkeypatch):
        out = self._fetch(monkeypatch, [self._ms("2024-07-01 12:00:00"), None])
        assert out["CreatedAt"].iloc[1] is None or pd.isna(out["CreatedAt"].iloc[1])
