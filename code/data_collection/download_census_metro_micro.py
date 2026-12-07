"""
Purpose:
    Download the Census Bureau's July 2023 metropolitan and micropolitan
    statistical area delineation files (the latest OMB delineations) and the
    OMB bulletin that defines them.

Notes:
    Why these files:
    - Metropolitan status is defined by the Office of Management and Budget
      (OMB), which groups counties into Core Based Statistical Areas (CBSAs).
      A CBSA is a "Metropolitan Statistical Area" (an urban core of 50,000+
      people) or a "Micropolitan Statistical Area" (an urban core of 10,000 to
      49,999). Counties in no CBSA are, by omission, outside any metro or micro
      area (often called "noncore" counties).
    - List 1 assigns each county in a CBSA to its CBSA, with its metro/micro
      type and whether the county is central or outlying. It is defined for
      counties, not places.
    - List 2 names each CBSA's principal cities, with their place FIPS codes.
    - These files are downloaded only; nothing in the project uses them yet.

    How we got the URLs:
    - Landing page:
        - https://www.census.gov/geographies/reference-files/time-series/demo/metro-micro/delineation-files.html
    - That page links the two July 2023 files (list1_2023.xlsx and
      list2_2023.xlsx). The directory listing at
      https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/
      has no year after 2023, and the 2023/delineation-files/ listing shows
      both files as last modified on 2023-08-04 10:36 (as of December 7 2026).
    - The bulletin URL is the source cited in the last row of both files.

    File format:
    - The .xlsx files are saved byte for byte, as served. Each sheet has two
      title rows, a header row (row 3), one row per county (List 1) or
      principal city (List 2), a blank row, and two note rows at the bottom
      (the OMB standards and the bulletin). Read them with header=2 and drop
      the note rows; read FIPS codes as strings to keep their leading zeros.
    - List 1 includes Puerto Rico's municipios.

    No re-downloads:
    - Each file's name gets the date and time of the download, for posterity.
    - Before downloading, the script looks for an earlier download of the same
      file (with any timestamp). If one exists, it logs a warning and skips
      that file; delete the existing file to download it again.

Input:
    - None. The three URLs are constants below.

    Usage (from anywhere):
        uv run python code/data_collection/download_census_metro_micro.py

Output:
    - data/raw/census/metro_micro/list1_2023_<YYYY-MM-DD_HHMMSS>.xlsx: List 1,
      CBSAs, metropolitan divisions, and combined statistical areas (CSAs),
      one row per county in a CBSA. Columns (header row 3):
        - CBSA Code (str): 5-digit CBSA code.
        - Metropolitan Division Code (str): set only in the largest metro
          areas, which OMB splits into divisions.
        - CSA Code (str): 3-digit code of the combined statistical area, if
          the CBSA is part of one.
        - CBSA Title (str): e.g. "Aberdeen, SD".
        - Metropolitan/Micropolitan Statistical Area (str): "Metropolitan
          Statistical Area" or "Micropolitan Statistical Area".
        - Metropolitan Division Title (str), CSA Title (str): names of the
          above codes.
        - County/County Equivalent (str): county name, e.g. "Brown County".
        - State Name (str): full state name.
        - FIPS State Code (str): 2-digit state FIPS.
        - FIPS County Code (str): 3-digit county FIPS.
        - Central/Outlying County (str): "Central" or "Outlying".
    - data/raw/census/metro_micro/list2_2023_<YYYY-MM-DD_HHMMSS>.xlsx: List 2,
      principal cities of metro and micro areas, one row per principal city.
      Columns (header row 3):
        - CBSA Code (str), CBSA Title (str),
          Metropolitan/Micropolitan Statistical Area (str): as in List 1.
        - Principal City Name (str): e.g. "Aberdeen".
        - FIPS State Code (str): 2-digit state FIPS.
        - FIPS Place Code (str): 5-digit place FIPS; state + place FIPS is the
          7-character place GEOID used elsewhere in the project.
    - data/raw/census/metro_micro/OMB-Bulletin-23-01_<YYYY-MM-DD_HHMMSS>.pdf:
      OMB Bulletin No. 23-01 (July 21, 2023), which sets out these
      delineations.
    - data/logs/download_census_metro_micro/<YYYY-MM-DD>.log: run log
      (appended).

Author: Matthew DeVerna
"""

import os
from datetime import datetime
from pathlib import Path

import requests

from toolkit.utils import find_existing_downloads, setup_logging, timestamped_path

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
DELINEATION_BASE_URL = (
    "https://www2.census.gov/programs-surveys/metro-micro/geographies/"
    "reference-files/2023/delineation-files"
)
LIST1_URL = f"{DELINEATION_BASE_URL}/list1_2023.xlsx"
LIST2_URL = f"{DELINEATION_BASE_URL}/list2_2023.xlsx"
BULLETIN_URL = (
    "https://www.whitehouse.gov/wp-content/uploads/2023/07/OMB-Bulletin-23-01.pdf"
)
OUTPUT_DIR = Path("../../data/raw/census/metro_micro")
LOG_DIR = Path("../../data/logs/download_census_metro_micro")
REQUEST_TIMEOUT_SECONDS = 120

# One entry per file: the URL, the filename stem the timestamp is added to
# (the source's own filename), and the extension. All are saved byte for byte.
DOWNLOADS = [
    {"url": LIST1_URL, "stem": "list1_2023", "suffix": ".xlsx"},
    {"url": LIST2_URL, "stem": "list2_2023", "suffix": ".xlsx"},
    {"url": BULLETIN_URL, "stem": "OMB-Bulletin-23-01", "suffix": ".pdf"},
]


def download_file(url, out_path, logger):
    """
    Download one file and save it byte for byte.

    Parameters
    ----------
    url : str
        URL of the file.
    out_path : pathlib.Path
        Where to save it.
    logger : logging.Logger
        Logger for progress messages.
    """
    response = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    logger.info(
        f"Downloaded {url} ({len(response.content):,} bytes; "
        f"Last-Modified: {response.headers.get('Last-Modified', 'not given')})"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(response.content)
    logger.info(f"Saved {out_path}")


def main():
    """
    Download each file unless an earlier download of it already exists.
    """
    log_file = LOG_DIR / f"{datetime.now().strftime('%Y-%m-%d')}.log"
    logger = setup_logging(
        log_level="INFO", log_file=str(log_file), console_output=True, append_mode=True
    )
    logger.info("Downloading OMB July 2023 metro/micro delineation files")

    for item in DOWNLOADS:
        existing = find_existing_downloads(OUTPUT_DIR, item["stem"], item["suffix"])
        if existing:
            logger.warning(
                f"{item['stem']}{item['suffix']} already exists: "
                f"{', '.join(str(p) for p in existing)}. "
                "Delete the existing file if you want to re-download it. Skipping."
            )
            continue
        out_path = timestamped_path(OUTPUT_DIR, item["stem"], item["suffix"])
        download_file(item["url"], out_path, logger)

    logger.info("Done")


if __name__ == "__main__":
    main()
