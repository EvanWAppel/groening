"""Portland-metro configuration — the one file that encodes *which city*.

Every city-specific value (ArcGIS service roots, EPA AQS FIPS codes, NOAA station,
USGS gauge, year ranges, source URLs) lives here. ``build_warehouse.py`` imports
from this module; swapping the whole app to another metro is a single-file edit.

Interview outcomes (2026-08-11):
  - Metro breadth : full tri-county — Multnomah (051) + Washington (067)
                    + Clackamas (005).
  - Water body    : Willamette River (USGS Water Data).
  - Drop list     : drop Marriage & Fire if no easy machine-readable feed.
  - Deploy        : standalone Railway.

Each endpoint below is a *full* ArcGIS layer base URL (FeatureServer *or*
MapServer — Portland mixes both), because ``fetch_layer`` takes the base URL
directly rather than composing org/service/layer the way the Elvis original did.
"""

# --------------------------------------------------------------------------- #
# ArcGIS org / service roots                                                   #
# --------------------------------------------------------------------------- #
# PortlandMaps Open Data services (City of Portland). Note these are MapServer
# endpoints served from portlandmaps.com, not the arcgis.com FeatureServer org.
PORTLANDMAPS_OD = "https://www.portlandmaps.com/od/rest/services"

# Planning & Development open-data service (permits, land-use, etc.).
COP_PLANNING = f"{PORTLANDMAPS_OD}/COP_OpenData_PlanningDevelopment/MapServer"

# Environment open-data service (parks, wetlands, streams, watersheds, etc.).
COP_ENVIRONMENT = f"{PORTLANDMAPS_OD}/COP_OpenData_Environment/MapServer"

# Transportation open-data service (bike network, streets, etc.).
COP_TRANSPORTATION = f"{PORTLANDMAPS_OD}/COP_OpenData_Transportation/MapServer"

# Boundary open-data service (neighborhoods, districts, etc.).
COP_BOUNDARY = f"{PORTLANDMAPS_OD}/COP_OpenData_Boundary/MapServer"

# --------------------------------------------------------------------------- #
# Neighborhood Boundaries — choropleth base layer — VERIFIED live 2026-09-27   #
# --------------------------------------------------------------------------- #
# Layer 3 = "Neighborhood Boundaries", 125 polygons. Field NAME holds the
# neighborhood name. Polygon geometry reprojected to WGS84 via outSR. This is a
# support layer (not its own topic page): every geocoded point dataset is tagged
# with its containing neighborhood at build time so the choropleth maps can shade
# per-neighborhood counts.
NEIGHBORHOODS_LAYER_URL = f"{COP_BOUNDARY}/3"

# --------------------------------------------------------------------------- #
# Building Permits (vertical-slice topic) — VERIFIED live 2026-08-11           #
# --------------------------------------------------------------------------- #
# Layer 89 = "Residential Building Permits", point geometry (WGS84 via outSR),
# ~36k rows. Fields include ISSUEDATE/INDATE (esri date), STATUS, YEAR_,
# NEWCLASS, NEWTYPE, NBRHOOD, VALUATION, NEW_UNITS, SQFT, WORKDESC, PROP_ADDRE.
PERMITS_LAYER_URL = f"{COP_PLANNING}/89"

# --------------------------------------------------------------------------- #
# Affordable Housing — Portland Housing Bureau "Rental Portfolio" — VERIFIED   #
# live 2026-09-26                                                              #
# --------------------------------------------------------------------------- #
# Layer 221 = "Rental Portfolio", ~380 point rows: the Housing Bureau's portfolio
# of financed/regulated affordable rental projects. Total_Unit / Regulated_Units,
# Year_Complet, Building_Type, Analysis_Area, and bond/TIF flags. Point geometry
# reprojected to WGS84 via outSR.
HOUSING_LAYER_URL = f"{COP_PLANNING}/221"

# --------------------------------------------------------------------------- #
# Historic Resources — City Historic Resource Inventory — VERIFIED live         #
# 2026-09-26                                                                   #
# --------------------------------------------------------------------------- #
# Layer 132 = "Historic Resource Inventory", ~4,376 points: surveyed historic
# buildings/sites with architectural STYLE, significance RANK (I/II/III/
# designated), RESOURCE_TYPE, NEIGHBORHOOD, ARCHITECT, and a free-text YEAR_BUILT
# ("ca. 1907", "1945-1951") parsed to a 4-digit year in staging (bounded to a
# sane range — some rows carry bad values). Point geometry -> WGS84.
HISTORIC_LAYER_URL = f"{COP_PLANNING}/132"

# --------------------------------------------------------------------------- #
# Parks — VERIFIED live 2026-08-11                                             #
# --------------------------------------------------------------------------- #
# Layer 35 = "Parks", 316 boundary polygons. Fields: NAME, ACRES, PROPERTYID.
# Native SR is Web Mercator; pass outSR=4326. Compute centroids for PyDeck.
# Portland publishes no park-level water-feature attribute — that Elvis flag is
# dropped (and logged). A wetlands/stream spatial intersect could revive it later.
PARKS_LAYER_URL = f"{COP_ENVIRONMENT}/35"

# Layer 220 = "Parks Tree Inventory", 25,734 points with taxonomy (Common_name,
# Genus, Genus_species), size (DBH, TreeHeight, Condition), and ecosystem-benefit
# metrics (carbon storage/sequestration, stormwater, pollution removal). WGS84.
TREES_LAYER_URL = f"{COP_ENVIRONMENT}/220"

# Layer 26 = "Heritage Trees", ~463 points: individually City-designated,
# protected landmark trees (a distinct program from the bulk inventory above).
# Species (COMMON/SCIENTIFIC), size (HEIGHT/DIAMETER/CIRCUMF), YEAR_Designated,
# Ownership, Neighborhood, Native, and a Delist_Date for removed designations.
HERITAGE_TREES_URL = f"{COP_ENVIRONMENT}/26"

# --------------------------------------------------------------------------- #
# EPA AQS — keyless bulk daily files, filtered by state/county FIPS            #
# --------------------------------------------------------------------------- #
# Oregon = 41; tri-county = Multnomah 051, Washington 067, Clackamas 005.
AQS_STATE = "41"
AQS_COUNTIES = ["051", "067", "005"]
AQS_FILE_URL = "https://aqs.epa.gov/aqsweb/airdata/daily_{param}_{year}.zip"
AQS_PARAMS = {"88101": "PM2.5", "44201": "Ozone"}  # param code -> label
# Each national file is ~200-300 MB and is filtered down to a few hundred
# tri-county rows, so keep the window modest to bound build time/bandwidth.
# 2024 is the last authoritative year (verified 2026-08-11).
AQS_START_YEAR = 2019
AQS_END_YEAR = 2024
# EPA ships multiple rows per site-day; keep only the duration that carries a
# daily value + AQI. Ozone is published as an 8-hour running average.
AQS_DURATIONS = {
    "88101": {"24 HOUR", "24-HR BLK AVG"},
    "44201": {"8-HR RUN AVG BEGIN HOUR"},
}
# Note: no EPA regulatory PM2.5 monitor in Clackamas (005); only Ozone. Logged.

# --------------------------------------------------------------------------- #
# NOAA GHCN-Daily — Portland International Airport (PDX)                        #
# --------------------------------------------------------------------------- #
NOAA_STATION = "USW00024229"  # PDX
WEATHER_URL = (
    "https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/"
    f"access/{NOAA_STATION}.csv"
)

# --------------------------------------------------------------------------- #
# Signature water body — Willamette River (USGS) — VERIFIED 2026-08-11         #
# --------------------------------------------------------------------------- #
# Site 14211720 = "Willamette River at Portland, OR" (downtown, tidal). Use
# DISCHARGE (00060, cfs) — gage height (00065) has NO daily series here. Daily
# record 1972-10-01 -> present. Legacy waterservices.usgs.gov NWIS dv stopped
# answering on 2026-11-28 (found in gregan); this reads the USGS Water Data OGC
# API's daily means (statistic 00003), what NWIS dv served.
USGS_WILLAMETTE_SITE = "14211720"
USGS_DISCHARGE_PARAM = "00060"
USGS_DAILY_URL = (
    "https://api.waterdata.usgs.gov/ogcapi/v0/collections/daily/items?f=json"
    f"&monitoring_location_id=USGS-{USGS_WILLAMETTE_SITE}"
    f"&parameter_code={USGS_DISCHARGE_PARAM}&statistic_id=00003"
    "&time=1972-10-01/{end}"
    "&properties=time,value,approval_status&skipGeometry=true&limit=50000"
)

# --------------------------------------------------------------------------- #
# Police / crime — PortlandMaps ArcGIS "Public/Crime" — VERIFIED 2026-08-11    #
# --------------------------------------------------------------------------- #
# Rolling trailing-12-month window (not full history), WGS84 points, block-level
# offset. REPORTED_DATETIME is esri date (epoch ms). Three crime-against layers.
CRIME_MAPSERVER = "https://www.portlandmaps.com/arcgis/rest/services/Public/Crime/MapServer"
CRIME_LAYER_URLS = {
    "Property": f"{CRIME_MAPSERVER}/1",
    "Person": f"{CRIME_MAPSERVER}/40",
    "Society": f"{CRIME_MAPSERVER}/59",
}

# --------------------------------------------------------------------------- #
# Service requests (311) — PortlandMaps ArcGIS "Public" — VERIFIED 2026-09-27  #
# --------------------------------------------------------------------------- #
# Portland publishes no generic 311 feed; these are the two non-sensitive,
# row-level request layers (the IRP campsite-report layers are ruled OUT on
# sensitivity grounds — DECISIONS.md 2026-09-27). Both are WGS84 points.
# Graffiti: BPS "Graffiti Reports", ~49k rows, Sept 2022 -> present; CreatedAt
#   (esri date), Status (closed/solved/open/new/pending), Graffiti_Status detail.
# Potholes: PBOT "Pothole Repair Reports", rolling last 12 months (~6k rows);
#   ITEM_DATE_CREATED (esri date), ITEM_STATUS (Closed/Open/In Progress).
PORTLANDMAPS_PUBLIC = "https://www.portlandmaps.com/arcgis/rest/services/Public"
GRAFFITI_LAYER_URL = f"{PORTLANDMAPS_PUBLIC}/BPS_Graffiti/MapServer/1"
POTHOLES_LAYER_URL = f"{PORTLANDMAPS_PUBLIC}/PBOT_Maintenance/MapServer/0"

# --------------------------------------------------------------------------- #
# Short-Term Rentals — PortlandMaps report API — VERIFIED 2026-08-11           #
# --------------------------------------------------------------------------- #
# NOT ArcGIS: a ColdFusion report with JSON/CSV export, paginated at 100/page.
# Coordinates are web_merc_x/web_merc_y in EPSG:3857 — reproject to WGS84 in ELT.
STR_REPORT_URL = "https://www.portlandmaps.com/reports/index.cfm?action=short-term-rental"
STR_PAGE_SIZE = 100

# --------------------------------------------------------------------------- #
# Bike network — PortlandMaps Transportation MapServer — VERIFIED 2026-08-11   #
# --------------------------------------------------------------------------- #
# Layer 75 = "Bicycle Network" polylines, ~40k segments. YearBuilt drives a
# "miles built per year" + cumulative-network-growth story. Attributes only
# (no geometry) are needed for the charts. Facility = facility-type code.
BIKE_NETWORK_URL = f"{COP_TRANSPORTATION}/75"

# --------------------------------------------------------------------------- #
# Urban Growth Boundary — Metro RLIS (ArcGIS Online) — VERIFIED 2026-10-23      #
# --------------------------------------------------------------------------- #
# Official RLIS layer, owner OregonMetro.RLIS (item e3a9453a1ce547a7b2ee4baac037540e,
# RLIS metadata #178). Replaces the Metro DRC services1 .../Urban_Growth_Boundary
# layer, retired ~2026-10-18 ("Invalid URL"). Single dissolved polygon (~410 sq
# mi), no amendment history. Native SR is Oregon StatePlane (wkid 2913, feet) —
# pass outSR=4326. AREA is square feet (the old layer called it AREA_).
UGB_URL = (
    "https://services2.arcgis.com/McQ0OlIABe29rJJy/arcgis/rest/services/"
    "Urban_Growth_Boundary_UGB/FeatureServer/0"
)

# --------------------------------------------------------------------------- #
# Marriage — Oregon Health Authority vital stats (aggregate) — VERIFIED        #
# --------------------------------------------------------------------------- #
# No record-level feed (privacy). OHA publishes county x month marriage COUNTS
# with a same-sex breakout, 1995-present, one sheet per year, in a single XLSX.
MARRIAGE_XLSX_URL = (
    "https://www.oregon.gov/oha/PH/BIRTHDEATHCERTIFICATES/"
    "AllStatisticsMarriageData/MarriagesCountyByMonth1995-now.xlsx"
)
MARRIAGE_COUNTY = "Multnomah"

# --------------------------------------------------------------------------- #
# Air travel — BTS international passenger API (Socrata) — VERIFIED 2026-08-11  #
# --------------------------------------------------------------------------- #
# No gaming analog for Portland (Elvis's tourism page was gaming-heavy), so this
# is reframed as air travel. BTS International_Report_Passengers (dataset
# xgub-n9bw), monthly 1990-2025, keyless. International only; PDX is usg_apt.
# Server-side aggregate: one row per (year, month) with summed passengers.
BTS_PDX_INTL_URL = (
    "https://data.transportation.gov/resource/xgub-n9bw.csv"
    "?usg_apt=PDX&$select=year,month,sum(total)&$group=year,month"
    "&$order=year,month&$limit=50000"
)

# --------------------------------------------------------------------------- #
# Restaurant inspections — Multnomah County (MyHealthDepartment) — VERIFIED    #
# --------------------------------------------------------------------------- #
# Multnomah County Environmental Health publishes food/pool/lodging inspections
# on the MyHealthDepartment platform. The browse list POSTs a `searchInspections`
# task to the SITE ROOT (not an ArcGIS/REST path); it returns JSON rows with the
# establishment name, address, sanitation score (0-100 for food), inspection
# type, purpose, and date — but NO coordinates (address only, so no map).
# Gotchas (verified 2026-08-12):
#   - The host 403s clients without a browser-ish User-Agent; USER_AGENT below
#     already passes, so no per-host TLS/UA special-casing is required.
#   - A single query is hard-capped at ~225 rows (resultOffset >= 225 => "bad
#     request") and pages 25 at a time, so build_warehouse tiles the rolling
#     window into date ranges and splits any that overflow the cap.
#   - The searchable database only retains ~1 year of inspections.
INSPECTIONS_URL = "https://inspections.myhealthdepartment.com/"
INSPECTIONS_PATH = "multco-eh"  # Multnomah County Environmental Health jurisdiction
INSPECTIONS_MONTHS = 6  # rolling history to pull (bounded by ~225-row/query cap)
# Base date-window size. All-facility volume is ~20-80/day, so a 3-day window
# stays well under the 225-row cap and rarely needs splitting — fewer total
# requests (and no wasted re-fetch) than a wide window that keeps overflowing.
INSPECTIONS_WINDOW_DAYS = 3
INSPECTIONS_PAGE_SIZE = 25  # server caps a page at 25 regardless of requested count
INSPECTIONS_CAP = 225  # server refuses resultOffset >= this within one window
# Date windows are independent, so fetch them concurrently — the pull is entirely
# I/O-bound on a ~2s/request server. Tuned to 3: the county endpoint throttles
# (403s + connection timeouts) at 6-way load but tolerates 3 cleanly, roughly
# halving wall-clock (~22min -> ~11min) without triggering anti-abuse limits.
INSPECTIONS_CONCURRENCY = 3
# Hundreds of requests over a rate-limited county endpoint => a transient
# timeout/reset is likely at least once; retry with exponential backoff before
# aborting the whole build.
INSPECTIONS_RETRIES = 4

# --------------------------------------------------------------------------- #
# Transit — TriMet GTFS static feed — VERIFIED live 2026-09-26                 #
# --------------------------------------------------------------------------- #
# The regional transit agency publishes a standard GTFS zip (keyless, public):
# routes.txt (81 routes, route_type = mode), stops.txt (6,027 stops, WGS84
# lat/lon), trips.txt (~68k scheduled trips), calendar.txt (which days each
# service_id runs, over which date range), and much more. We keep routes + stops
# for the network, and trips + calendar for service frequency (trips per route on
# a reference weekday / Saturday / Sunday, resolved in dbt). stop_times.txt
# (~230 MB) is skipped: trip counts need no stop-level times. route_type is a
# GTFS-standard enum mapped to a mode label in staging, not here.
TRIMET_GTFS_URL = "https://developer.trimet.org/schedule/gtfs.zip"
# table_name -> (zip member, columns to keep). Columns are read as strings and
# cast/normalized in staging, matching every other topic.
GTFS_MEMBERS = {
    "transit_routes": (
        "routes.txt",
        ["route_id", "route_short_name", "route_long_name", "route_type", "route_color"],
    ),
    "transit_stops": (
        "stops.txt",
        ["stop_id", "stop_name", "stop_lat", "stop_lon", "location_type"],
    ),
    "transit_trips": (
        "trips.txt",
        ["route_id", "service_id", "trip_id", "direction_id"],
    ),
    "transit_calendar": (
        "calendar.txt",
        [
            "service_id", "monday", "tuesday", "wednesday", "thursday", "friday",
            "saturday", "sunday", "start_date", "end_date",
        ],
    ),
}

# --------------------------------------------------------------------------- #
# Shared fetch tuning                                                          #
# --------------------------------------------------------------------------- #
PAGE_SIZE = 2000
USER_AGENT = {"User-Agent": "Mozilla/5.0 (compatible; groening-data/1.0)"}

# IANA zone for the metro's wall clock. ArcGIS dates arrive as UTC epoch ms;
# fetch_layer converts them here so staging's local-time reading is correct.
LOCAL_TZ = "America/Los_Angeles"

# Municipal / clerk / health bulk files are frequently Windows-1252, not UTF-8.
BULK_ENCODING = "cp1252"

# --------------------------------------------------------------------------- #
# Source catalog — provenance for the Sources & Methodology page               #
# --------------------------------------------------------------------------- #
# One entry per raw table (key == the raw.* table name, which also keys
# mart_build_metadata's row counts). This is city-specific provenance, so it
# lives in the one "which city" file: swapping metros re-points these too. The
# Sources page joins this catalog with the build-provenance mart's row counts.
#
# `page`     : views/<page>.py slug the row links to (all == key except bike;
#              the neighborhoods support layer points at the sources page).
# `publisher`: the agency that publishes the data.
# `url`      : the exact endpoint we fetch (the config constant above), so the
#              page cites where the data literally comes from, not a landing page.
# `coverage` : temporal/extent coverage (verified 2026-08-11; see comments above).
# `grain`    : one-line description of a row + the key raw->mart transform.
# `license`  : verified against each publisher's actual open-data terms
#              (researched 2026-09-27). Federal works are U.S. public domain;
#              municipal/state strings below cite the governing license + URL.
#              Confidence notes are in DECISIONS.md — TriMet GTFS and the OHA/
#              Multnomah "no explicit license" strings are the softer ones.

# City of Portland PortlandMaps Open Data is released under the Open Data Commons
# Public Domain Dedication & License (PDDL) v1.0 per the City's Open Data ToS
# (https://www.portlandmaps.com/bps/arpa/tos.pdf, §VI, rev. 2022-07-05).
_LICENSE_PORTLAND = (
    "Public domain — Open Data Commons PDDL v1.0 "
    "(City of Portland Open Data ToS; https://www.portlandmaps.com/bps/arpa/tos.pdf)"
)
# Crime is served from the PortlandMaps Public/Crime service (not the /od/ portal),
# so name the service explicitly while still citing the same City ToS.
_LICENSE_PORTLAND_CRIME = (
    "City of Portland — PortlandMaps Public/Crime service, Open Data ToS "
    "(PDDL v1.0; https://www.portlandmaps.com/bps/arpa/tos.pdf)"
)
# Graffiti + pothole reports likewise live in the PortlandMaps Public folder,
# not the /od/ portal; same City ToS, named per service.
_LICENSE_PORTLAND_REQUESTS = (
    "City of Portland — PortlandMaps Public/BPS_Graffiti + PBOT_Maintenance services, "
    "Open Data ToS (PDDL v1.0; https://www.portlandmaps.com/bps/arpa/tos.pdf)"
)
_LICENSE_RLIS = (
    "Metro RLIS Open Database License (ODbL-style) — attribution + share-alike "
    "(https://rlisdiscovery.oregonmetro.gov/pages/open-database-license)"
)
_LICENSE_TRIMET = (
    "TriMet GTFS static feed — publicly published, keyless; "
    "TriMet developer Terms of Use (https://developer.trimet.org/GTFS.shtml)"
)
_LICENSE_OHA = (
    "Oregon Health Authority aggregate vital statistics — public State of Oregon "
    "publication (no explicit reuse license stated)"
)
_LICENSE_MULTCO = (
    "Multnomah County Environmental Health public records (via MyHealthDepartment) "
    "— no explicit reuse license or warranty"
)

SOURCES = {
    "building_permits": {
        "title": "Building Permits", "page": "building_permits",
        "publisher": "City of Portland — PortlandMaps Open Data",
        "url": PERMITS_LAYER_URL, "coverage": "~1995 – present",
        "grain": "One row per residential permit; geocoded to WGS84 points.",
        "license": _LICENSE_PORTLAND,
    },
    "parks": {
        "title": "Parks", "page": "parks",
        "publisher": "Portland Parks & Recreation — PortlandMaps",
        "url": PARKS_LAYER_URL, "coverage": "Current inventory",
        "grain": "One row per park; boundary polygon reduced to a centroid.",
        "license": _LICENSE_PORTLAND,
    },
    "trees": {
        "title": "Trees", "page": "trees",
        "publisher": "Portland Parks & Recreation — PortlandMaps",
        "url": TREES_LAYER_URL, "coverage": "Current inventory",
        "grain": "One row per inventoried street/park tree (taxonomy + benefits).",
        "license": _LICENSE_PORTLAND,
    },
    "crime": {
        "title": "Reported Crime", "page": "crime",
        "publisher": "Portland Police Bureau — PortlandMaps",
        "url": CRIME_MAPSERVER, "coverage": "Rolling trailing 12 months",
        "grain": "One row per reported offense; three crime-against layers unioned.",
        "license": _LICENSE_PORTLAND_CRIME,
    },
    "service_requests": {
        "title": "Service Requests", "page": "service_requests",
        "publisher": "BPS (graffiti) + PBOT (potholes) — PortlandMaps",
        "url": PORTLANDMAPS_PUBLIC,
        "coverage": "Graffiti Sept 2022 – present; potholes rolling 12 months",
        "grain": "One row per graffiti or pothole report; status normalized to Open/Closed.",
        "license": _LICENSE_PORTLAND_REQUESTS,
    },
    "short_term_rentals": {
        "title": "Short-Term Rentals", "page": "short_term_rentals",
        "publisher": "City of Portland — PortlandMaps report API",
        "url": STR_REPORT_URL, "coverage": "Current registry",
        "grain": "One row per ASTR permit; Web Mercator coords reprojected to WGS84.",
        "license": _LICENSE_PORTLAND,
    },
    "bike_network": {
        "title": "Bike Network", "page": "bike",
        "publisher": "Portland Bureau of Transportation — PortlandMaps",
        "url": BIKE_NETWORK_URL, "coverage": "Segments with a recorded build year",
        "grain": "One row per bikeway segment; aggregated to miles built per year.",
        "license": _LICENSE_PORTLAND,
    },
    "ugb": {
        "title": "Urban Growth Boundary", "page": "ugb",
        "publisher": "Metro (regional government) — RLIS",
        "url": UGB_URL, "coverage": "Current boundary (no amendment history)",
        "grain": "Single dissolved polygon; area + outer ring for the map.",
        "license": _LICENSE_RLIS,
    },
    "air_quality": {
        "title": "Air Quality", "page": "air_quality",
        "publisher": "U.S. EPA — Air Quality System (AQS)",
        "url": "https://aqs.epa.gov/aqsweb/airdata/", "coverage": "2019 – 2024",
        "grain": "One row per site-day; PM2.5 + Ozone, tri-county filtered.",
        "license": "U.S. public domain",
    },
    "weather": {
        "title": "Rain & Records", "page": "weather",
        "publisher": "NOAA — GHCN-Daily (station USW00024229, PDX)",
        "url": WEATHER_URL, "coverage": "1938 – present",
        "grain": "One row per day at PDX; units normalized to °F / inches.",
        "license": "U.S. public domain",
    },
    "willamette": {
        "title": "Willamette River", "page": "willamette",
        "publisher": "U.S. Geological Survey — Water Data (site 14211720)",
        "url": "https://api.waterdata.usgs.gov/ogcapi/v0/", "coverage": "1972 – present",
        "grain": "One row per day; mean discharge (cfs) with a provisional flag.",
        "license": "U.S. public domain",
    },
    "tourism": {
        "title": "Air Travel", "page": "tourism",
        "publisher": "U.S. Bureau of Transportation Statistics (BTS)",
        "url": "https://data.transportation.gov/resource/xgub-n9bw",
        "coverage": "1990 – 2025", "grain": "One row per month; PDX international passengers.",
        "license": "U.S. public domain",
    },
    "marriage": {
        "title": "Marriages", "page": "marriage",
        "publisher": "Oregon Health Authority — vital statistics",
        "url": MARRIAGE_XLSX_URL, "coverage": "1995 – present",
        "grain": "One row per year (Multnomah); aggregate counts + same-sex breakout.",
        "license": _LICENSE_OHA,
    },
    "restaurant_inspections": {
        "title": "Restaurant Inspections", "page": "restaurant_inspections",
        "publisher": "Multnomah County Environmental Health (MyHealthDepartment)",
        "url": INSPECTIONS_URL, "coverage": "Rolling ~6 months",
        "grain": "One row per inspection; 0–100 sanitation score (no coordinates).",
        "license": _LICENSE_MULTCO,
    },
    "transit_routes": {
        "title": "Transit — Routes", "page": "transit",
        "publisher": "TriMet — GTFS static feed",
        "url": TRIMET_GTFS_URL, "coverage": "Current published schedule",
        "grain": "One row per route; GTFS route_type mapped to a mode label.",
        "license": _LICENSE_TRIMET,
    },
    "transit_stops": {
        "title": "Transit — Stops", "page": "transit",
        "publisher": "TriMet — GTFS static feed",
        "url": TRIMET_GTFS_URL, "coverage": "Current published schedule",
        "grain": "One row per stop; WGS84 lat/lon for the map.",
        "license": _LICENSE_TRIMET,
    },
    "transit_trips": {
        "title": "Transit — Trips", "page": "transit",
        "publisher": "TriMet — GTFS static feed",
        "url": TRIMET_GTFS_URL, "coverage": "Current published schedule",
        "grain": "One row per scheduled trip (route, service pattern, direction); "
        "counted per route on a reference weekday/Saturday/Sunday.",
        "license": _LICENSE_TRIMET,
    },
    "transit_calendar": {
        "title": "Transit — Service Calendar", "page": "transit",
        "publisher": "TriMet — GTFS static feed",
        "url": TRIMET_GTFS_URL, "coverage": "Current published schedule",
        "grain": "One row per service pattern: the weekdays it runs and its date range.",
        "license": _LICENSE_TRIMET,
    },
    "housing": {
        "title": "Affordable Housing", "page": "housing",
        "publisher": "Portland Housing Bureau — PortlandMaps",
        "url": HOUSING_LAYER_URL, "coverage": "Regulated portfolio to date",
        "grain": "One row per regulated affordable-housing project (WGS84 point).",
        "license": _LICENSE_PORTLAND,
    },
    "heritage_trees": {
        "title": "Heritage Trees", "page": "heritage_trees",
        "publisher": "Portland Parks & Recreation (Urban Forestry) — PortlandMaps",
        "url": HERITAGE_TREES_URL, "coverage": "Designated 1973 – present",
        "grain": "One row per designated heritage tree; active (non-delisted) only in staging.",
        "license": _LICENSE_PORTLAND,
    },
    "historic": {
        "title": "Historic Resources", "page": "historic",
        "publisher": "City of Portland (Historic Resource Inventory) — PortlandMaps",
        "url": HISTORIC_LAYER_URL, "coverage": "Surveyed inventory",
        "grain": "One row per historic resource; free-text year parsed to a 4-digit year.",
        "license": _LICENSE_PORTLAND,
    },
    # Support layer, not a topic: every choropleth page shades by these polygons.
    "neighborhoods": {
        "title": "Neighborhood Boundaries", "page": "sources",
        "publisher": "City of Portland — PortlandMaps Open Data",
        "url": NEIGHBORHOODS_LAYER_URL, "coverage": "Current boundaries",
        "grain": "One row per neighborhood polygon (WGS84 ring); points are tagged "
        "to it by point-in-polygon for the choropleth maps.",
        "license": _LICENSE_PORTLAND,
    },
}


# Topics from the Elvis blueprint that Portland does not publish as a clean,
# machine-readable open feed (verified 2026-08-11). build_warehouse logs these at
# build time; the Sources page lists them so a dropped topic never reads as "done".
DROPPED_TOPICS = {
    "fire_inspections": "Portland Fire & Rescue publishes only station/district "
    "polygons — no inspection or incident records feed.",
    "business_licenses": "Portland's business license is a Revenue tax, not an open "
    "registry; the legacy CivicApps dataset is decommissioned.",
    "public_art": "Only a 42-point unofficial downtown scrape (~2012) exists; RACC "
    "publishes no machine-readable geo feed of its full collection.",
    "tree_canopy": "Portland's Urban Forestry canopy assessment is published as "
    "raster/land-cover snapshots, not a clean tabular canopy-over-time feed — no "
    "machine-readable time series to chart. (The Trees page covers the street-tree "
    "inventory instead.)",
}


# Raw tables that fall back to their last good snapshot in data/<table>_raw.parquet
# when the live fetch fails or returns zero rows (Evan's option (c), DECISIONS.md
# 2026-10-24), so one publisher going dark doesn't block every deploy. The fallback
# logs a WARNING and the topic's page shows a "data as of <snapshot date>" notice.
# Every topic not listed here stays fatal. `neighborhoods` is deliberately absent:
# every point topic is tagged against it, so it must be live. restaurant_inspections
# is on its snapshot on every Railway build (the API 403s datacenter IPs).
SNAPSHOT_FALLBACK_TOPICS = frozenset(
    {
        "ugb",
        "building_permits",
        "parks",
        "housing",
        "historic",
        "trees",
        "heritage_trees",
        "bike_network",
        "crime",
        "service_requests",
        "short_term_rentals",
        "weather",
        "willamette",
        "air_quality",
        "marriage",
        "tourism",
        "restaurant_inspections",
        "transit_routes",
        "transit_stops",
        "transit_trips",
        "transit_calendar",
    }
)


def source_catalog_rows(row_counts: dict[str, int]) -> list[dict]:
    """Merge the SOURCES catalog with a table_name -> row_count mapping.

    Returns one display dict per catalogued source, in catalog order, with the
    row count attached. Raises if a counted table has no catalog entry — that
    means a new raw source shipped undocumented, which should surface loudly
    rather than silently miss the Sources page.
    """
    undocumented = set(row_counts) - set(SOURCES)
    if undocumented:
        raise KeyError(
            f"raw tables missing from SOURCES catalog: {sorted(undocumented)}"
        )
    return [
        {**meta, "table": table, "row_count": row_counts.get(table)}
        for table, meta in SOURCES.items()
    ]
