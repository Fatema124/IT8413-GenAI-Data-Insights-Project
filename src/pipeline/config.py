"""Central configuration for the PriceLens BH data pipeline (F1).

Everything that describes *the sources* (file names, versions, licence
statements, base period) or *a preparation decision* (how codes, labels and
missing values are handled) lives here, so the decisions are written down in
one place and the report can point to them.

Source numbers (Dataset 1-3) follow Section 2 of the approved proposal (G2).
"""
from __future__ import annotations

from pathlib import Path

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "data" / "raw"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"

# File names inside data/raw/. Rename here if your downloaded files differ.
RAW_FILES = {
    "D1": "01-consumer-price-index-division-and-group-index-number.csv",
    "D2": "02-cpi-division-index-number-by-nationality.csv",
    "D3": "CPI-Tables-_Jan2020-Oct_2023.xlsx",
}

# --------------------------------------------------------------------------
# Source metadata (shown in the app, the report export and the README)
# --------------------------------------------------------------------------
# Download dates as recorded in the proposal (Section 2); licence cl. 3.3(a) and brief 6.2.
# The committed CSV files also hold September 2026 (8,073 + 2,314 rows); DATA_END removes it,
# which leaves exactly the proposal's working copy (8,004 + 2,288 rows, to August 2026).
D12_RETRIEVED = "2026-10-13"
D3_RETRIEVED = "2026-10-27"

# Datasets 1-2 were extracted under version 1.0 (20 May 2025, read in full on 27/10/2026 for the proposal). iGA
# published version 1.1 on 1 November 2026; it was checked on 03/12/2026, and its clause 3.3(c) statement is
# the one quoted in LICENCE_SET_STATEMENT below.
LICENCE_NAME = "Bahrain Open Government Data License"
LICENCE_VERSIONS = "v1.0 of 20 May 2025 when extracted; v1.1 of 1 November 2026, checked 03/12/2026"
LICENCE_URL = "https://www.nea.gov.bh/Documents/OpenDataLicense.pdf"
LICENCE_CHECKED = "2026-12-03"
PORTAL_TERMS_URL = "https://data.gov.bh/pages/terms-and-conditions"   # the portal page that links the licence
PORTAL_POLICY_URL = "https://data.gov.bh/pages/open-data-policy/"      # the portal's open data policy page
D3_TERMS_URL = "https://www.iga.gov.bh/en/article/terms-of-use"

SOURCES = {
    "D1": {
        "title": "Consumer Price Index (CPI) - Division and Group - Index Number",
        "publisher": "Information & eGovernment Authority (iGA)",
        "url": "https://www.data.gov.bh/explore/dataset/01-consumer-price-index-division-and-group-index-number/",
        "coverage": "Monthly, Jan 2017 - Aug 2026 (working copy)",
        "retrieved": D12_RETRIEVED,
        "licence": f"{LICENCE_NAME} ({LICENCE_VERSIONS})",
        "licence_url": LICENCE_URL,
        "expected_rows": 8004,
    },
    "D2": {
        "title": "Consumers Price Index (CPI), Division - Index Numbers by Nationality",
        "publisher": "Information & eGovernment Authority (iGA)",
        "url": "https://www.data.gov.bh/explore/dataset/02-cpi-division-index-number-by-nationality/",
        "coverage": "Monthly, May 2019 - Aug 2026 (working copy)",
        "retrieved": D12_RETRIEVED,
        "licence": f"{LICENCE_NAME} ({LICENCE_VERSIONS})",
        "licence_url": LICENCE_URL,
        "expected_rows": 2288,
    },
    "D3": {
        "title": "Consumer Price Index - Tables, January 2020 - October 2023 (XLSX, published 30/10/2023)",
        "publisher": "Information & eGovernment Authority (iGA)",
        "url": "https://www.iga.gov.bh/en/category/statistical-publications",
        "coverage": "Weights (Table 2.01); headline from Jan 2011 (Table 1), 2010 derived",
        "retrieved": D3_RETRIEVED,
        "licence": "iGA website Terms of Use (not redistributed)",
        "licence_url": D3_TERMS_URL,
        "expected_rows": None,
    },
}

# The document collection (sources 4-10), exactly as approved in the proposal (Section 2), for the
# sources record (brief deliverable 6.2). Used by question answering over documents (F5); per the
# proposal's terms B and C the files themselves are not committed to the public repository.
MOIC_TERMS = "MOIC website Terms of Use"
MOIC_TERMS_URL = "https://moic.gov.bh/en/node/2671"
_MOIC_LAWS = "https://www.moic.gov.bh/en/regulations (section: Consumer Protection)"
_IGA_PUBS = "https://www.iga.gov.bh/en/category/statistical-publications (Economic Statistics, Consumer Price Index)"
DOCUMENTS = [
    {"n": 4, "title": "Law No. (35) of 2012 with respect to Consumer Protection. English translation by the "
                      "Legislation & Legal Opinion Commission, 14 pp. (not an official translation; Arabic "
                      "prevails, p. 14)",
     "publisher": "Ministry of Industry and Commerce (MOIC); translation by LLOC", "url": _MOIC_LAWS,
     "terms": MOIC_TERMS, "terms_url": MOIC_TERMS_URL, "retrieved": "2026-10-27"},
    {"n": 5, "title": "Law No. (28) of 2026 amending certain provisions of Law No. (35) of 2012. Arabic, "
                      "Official Gazette No. 3889, 18/06/2026, pp. 34-36",
     "publisher": "Ministry of Industry and Commerce (MOIC)", "url": _MOIC_LAWS,
     "terms": MOIC_TERMS, "terms_url": MOIC_TERMS_URL, "retrieved": "2026-10-27"},
    {"n": 6, "title": "Executive Regulation of Law No. 35 of 2012 (Ministerial Decision No. 66 of 2014). Arabic, "
                      "Official Gazette No. 3165, 17/07/2014, pp. 11-27",
     "publisher": "Ministry of Industry and Commerce (MOIC)", "url": _MOIC_LAWS,
     "terms": MOIC_TERMS, "terms_url": MOIC_TERMS_URL, "retrieved": "2026-10-27"},
    {"n": 7, "title": "Ministerial Order No. 51 of 2007 on sales discount controls. Arabic, Official Gazette "
                      "No. 2807, 06/09/2007, pp. 10-12",
     "publisher": "Ministry of Industry and Commerce (MOIC)", "url": _MOIC_LAWS,
     "terms": MOIC_TERMS, "terms_url": MOIC_TERMS_URL, "retrieved": "2026-10-27"},
    {"n": 8, "title": "Ministerial Order No. 14 of 2008 on non-manipulation of advertised prices. Arabic, "
                      "Official Gazette No. 2833, 06/03/2008, p. 7",
     "publisher": "Ministry of Industry and Commerce (MOIC)", "url": _MOIC_LAWS,
     "terms": MOIC_TERMS, "terms_url": MOIC_TERMS_URL, "retrieved": "2026-10-27"},
    {"n": 9, "title": "Consumer Price Index, September 2023: monthly release with methodology (10 pp., released "
                      "30/10/2023); latest release listed on iGA's Statistical Publications page as of 27/10/2026",
     "publisher": "Information & eGovernment Authority (iGA)", "url": _IGA_PUBS,
     "terms": "iGA website Terms of Use", "terms_url": D3_TERMS_URL, "retrieved": "2026-10-27"},
    {"n": 10, "title": "Know Your Right (إعرف حقك): published guidance for consumers and retailers on Law No. 35 "
                       "of 2012 and its regulation. Bilingual leaflet, 12 pp., file dated 12/12/2016, issued under "
                       "the Ministry's former name; it predates Law No. 28 of 2026",
     "publisher": "Consumer Protection Directorate, Ministry of Industry, Commerce and Tourism (now MOIC)",
     "url": "https://moic.gov.bh/en/publications (section: Consumer Protection, \"Know your right\"; the file "
            "itself: https://moic.gov.bh/sites/default/files/2021-09/Know%20your%20right.pdf, uploaded to the MOIC "
            "site in 09/2021)",
     "terms": MOIC_TERMS, "terms_url": MOIC_TERMS_URL, "retrieved": "2026-11-10"},
]

# How each `source` value in the prepared table is named in answers and on screen.
SOURCE_NAMES = {
    "D1": "Dataset 1",
    "D2": "Dataset 2",
    "D3": "Dataset 3 (iGA Table 1)",
    "D3-derived": "Dataset 3 (derived from iGA Table 1's 12-month change)",
}


def _ddmmyyyy(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


# Licence clause 3.3(c) sets the statement word for word, with the provider's name in place of <entity name>
# (version 1.1, checked 03/12/2026). Clause 3.3(a) adds the source and the extraction date, and 3.3(b) the
# label on our own analysis (OWN_ANALYSIS_NOTE). All are shown in the app, the exported report, the README
# and docs/sources.md.
LICENCE_SET_STATEMENT = (
    "Datasets provided by the Information & eGovernment Authority (iGA) via www.data.gov.bh are governed by "
    "the Bahrain Open Government Data License available at www.nea.gov.bh/Documents/OpenDataLicense.pdf. "
    "To the fullest extent permitted by law, the government is not liable for any damage or loss of any kind "
    "caused directly or indirectly by the use or availability of the datasets or any derived analyses or "
    "applications."
)
ATTRIBUTION = (
    f"{LICENCE_SET_STATEMENT} Source: Information & eGovernment Authority (iGA), www.data.gov.bh; "
    f"Datasets 1-2 extracted on {_ddmmyyyy(D12_RETRIEVED)}."
)
OWN_ANALYSIS_NOTE = (
    "Percentage changes, averages, rankings and contributions are computed "
    "by Group G2 from the published index numbers; they are not official iGA figures."
)

# --------------------------------------------------------------------------
# Measurement units
# --------------------------------------------------------------------------
BASE_PERIOD = "2019-04"          # April 2019 = 100 for every series
BASE_VALUE = 100.0
INDEX_UNIT = "index points (April 2019 = 100)"
WEIGHT_UNIT = "% of the CPI basket"
DISPLAY_DECIMALS = 1             # proposal Section 3: index values to 1 d.p.
GROUND_TRUTH_TOLERANCE = 0.1     # proposal Section 3: +/-0.1 on % changes

# Working-copy cut-off. The proposal's ground truth uses data up to August
# 2026 (8,004 + 2,288 rows). Later downloads add months; they are dropped
# here so every answer stays reproducible. Change only if the group agrees.
DATA_END = "2026-08"

# --------------------------------------------------------------------------
# Category labels
# --------------------------------------------------------------------------
HEADLINE_CODE = "0"
HEADLINE_NAME = "All items (headline CPI)"
NATIONAL = "National"
POPULATIONS = ("National", "Bahraini", "Non-Bahraini")

# Labels that refer to the headline index in either file (proposal: the
# headline row is labelled differently in D1 and D2).
HEADLINE_LABEL_PATTERNS = (
    r"^consumers?\s+price\s+index(s|es)?\b",
    r"^cpi$",
    r"^general\s+index",
    r"^all\s+items",
)

# Spelling fixes for category names, applied after whitespace cleaning.
# Add entries here when `python -m src.pipeline.inspect_raw` shows a variant.
NAME_FIXES: dict[str, str] = {
    "Consumer Price Indexs": HEADLINE_NAME,
    "Consumers Price Index - CPI": HEADLINE_NAME,
}

# Official COICOP division names (used when a file's label is misspelt).
DIVISION_NAMES = {
    "01": "Food and Non-Alcoholic Beverages",
    "02": "Alcoholic Beverages and Tobacco",
    "03": "Clothing and Footwear",
    "04": "Housing, Water, Electricity, Gas and Other Fuels",
    "05": "Furnishings, Household Equipment and Routine Household Maintenance",
    "06": "Health",
    "07": "Transport",
    "08": "Communication",
    "09": "Recreation and Culture",
    "10": "Education",
    "11": "Restaurants and Hotels",
    "12": "Miscellaneous Goods and Services",
}

# Nationality labels as they may appear in Dataset 2 -> canonical label.
NATIONALITY_MAP = {
    "bahraini": "Bahraini",
    "bahrainis": "Bahraini",
    "non-bahraini": "Non-Bahraini",
    "non bahraini": "Non-Bahraini",
    "non-bahrainis": "Non-Bahraini",
    "nonbahraini": "Non-Bahraini",
}

# --------------------------------------------------------------------------
# Column recognition
# --------------------------------------------------------------------------
# Headers are normalised (line breaks removed, lower-cased) and then matched
# by keyword. If a file uses names the rules cannot resolve, set them here,
# e.g. COLUMN_OVERRIDES["D1"] = {"value": "index number"}.
COLUMN_OVERRIDES: dict[str, dict[str, str]] = {"D1": {}, "D2": {}}

# Dataset 3 is not committed (iGA Terms of Use). `python -m scripts.download_sources`
# (and the app, on a fresh server) fetches it from iGA's website and checks that
# it is the same version the group used (SHA-256 fingerprint).
D3_DOWNLOAD_URL: str | None = ("https://www.iga.gov.bh/en/Media/Others/Statistical%20Publications/"
                                 "Economic%20Statistics/CPI/CPI-Tables-%20Jan2020-Oct%202023.xlsx")
D3_PAGE_URL = "https://www.iga.gov.bh/en/category/statistical-publications"
D3_SHA256 = "5b3f8ef1bdf5ebcf5bae98c216880411df5f7422ccef356641c0ed0820e7d14f"  # file used by the group

# Dataset 3 sheets. None = find automatically by searching cell text.
D3_WEIGHTS_SHEET: str | None = "2.01"  # Table 2.01: 'Expenditure Weights' column
D3_NATIONALITY_SHEET: str | None = "3"  # Table 3: index by nationality (cross-check of Dataset 2)
D3_HISTORY_SHEET: str | None = "1"     # Table 1: headline CPI, monthly from Jan 2011
D3_HISTORY_KEEP = ("2011-01", "2016-12")  # only these rows are used (proposal)
# Proposal Section 1 and Q20: Table 1's 12-month changes make every 2010 month
# derivable (index_2010 = index_2011 / (1 + change_12m / 100)). Derived rows are
# stored with source "D3-derived" and labelled as derived wherever they appear.
D3_DERIVE_2010 = True
D3_FINGERPRINT_CHECK = "Dataset 3 is the same file the group used (SHA-256)"

# --------------------------------------------------------------------------
# Monitoring priorities (supports the decision in proposal Section 1)
# --------------------------------------------------------------------------
# A division is flagged on each criterion below. Thresholds are the group's
# documented choice and are shown in the dashboard next to the table.
PRIORITY_RULES = {
    "rising_fastest_top_n": 3,      # top-N divisions by year-on-year change
    "furthest_from_base_top_n": 3,  # top-N by absolute change since April 2019
    "large_weight_min": 10.0,       # weight >= 10% of the basket
    "nationality_gap_min": 1.0,     # |Bahraini YoY - non-Bahraini YoY| >= 1.0 pt
}
