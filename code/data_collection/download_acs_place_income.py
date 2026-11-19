"""
Purpose:
    Download the Census Bureau's American Community Survey (ACS) 2020-2024
    5-year estimates of median household income (table B19013), which include
    one row for every US place.

Notes:
    Why this file:
    - Median household income is the one income measure used to describe the
      city samples (see code/cleaning/build_place_covariates.py). The 5-year
      ACS is the only ACS product that covers every place, however small.
    - The Census Data API now requires a key. The ACS "table-based Summary
      File" publishes the same estimates as one plain-text file per table, with
      no key, so anyone can re-run this script.

    How we got the URL:
    - Landing page: https://www.census.gov/programs-surveys/acs/data/summary-file.html
    - From there: "Table-Based Summary File" > 2024 > 5-Year > data/5YRData/,
      which lists one file per table: acsdt5y2024-b19013.dat.

    File format:
    - Pipe-delimited ("|") text with a header row, saved exactly as served.
    - One row per geography of every kind (nation, states, counties, places,
      tracts, ...). Places are the rows whose GEO_ID starts with "1600000US",
      followed by the 7-character place GEOID (state FIPS + place FIPS).
    - The Census writes special negative codes in place of numbers it cannot
      publish (e.g. -666666666 when too few households were sampled to compute a
      median). They are kept as served; the cleaning script turns them into
      missing values.

    No re-downloads:
    - The filename gets the date and time of the download, for posterity.
    - If an earlier download exists (with any timestamp), the script logs a
      warning and ends; delete the existing file to download it again.

Input:
    - None. The URL is a constant below.

    Usage (from anywhere):
        uv run python code/data_collection/download_acs_place_income.py

Output:
    - data/raw/census/acs/acsdt5y2024-b19013_<YYYY-MM-DD_HHMMSS>.dat: the
      Census file, with columns:
        - GEO_ID (str): geography identifier; "1600000US" + place GEOID for
          places.
        - B19013_E001 (int): median household income in the past 12 months,
          in 2024 inflation-adjusted dollars (estimate).
        - B19013_M001 (int): its margin of error (90% confidence level).
    - data/logs/download_acs_place_income/<YYYY-MM-DD>.log: run log (appended).

Author: Matthew DeVerna
"""

import os
from datetime import datetime
from pathlib import Path

import requests

from toolkit.utils import find_existing_downloads, setup_logging, timestamped_path

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
URL = (
    "https://www2.census.gov/programs-surveys/acs/summary_file/2024/"
    "table-based-SF/data/5YRData/acsdt5y2024-b19013.dat"
)
STEM = "acsdt5y2024-b19013"
SUFFIX = ".dat"
OUTPUT_DIR = Path("../../data/raw/census/acs")
LOG_DIR = Path("../../data/logs/download_acs_place_income")
REQUEST_TIMEOUT_SECONDS = 120


def main():
    """
    Download the file unless an earlier download of it already exists.
    """
    log_file = LOG_DIR / f"{datetime.now().strftime('%Y-%m-%d')}.log"
    logger = setup_logging(
        log_level="INFO", log_file=str(log_file), console_output=True, append_mode=True
    )
    logger.info("Downloading ACS 2020-2024 median household income (B19013)")

    existing = find_existing_downloads(OUTPUT_DIR, STEM, SUFFIX)
    if existing:
        logger.warning(
            f"{STEM}{SUFFIX} already exists: {', '.join(str(p) for p in existing)}. "
            "Delete the existing file if you want to re-download it. Skipping."
        )
        return

    response = requests.get(URL, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    logger.info(
        f"Downloaded {URL} ({len(response.content):,} bytes; "
        f"Last-Modified: {response.headers.get('Last-Modified', 'not given')})"
    )

    # Saved byte for byte: the file is plain ASCII (identifiers and numbers).
    out_path = timestamped_path(OUTPUT_DIR, STEM, SUFFIX)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(response.content)
    logger.info(f"Saved {out_path}")
    logger.info("Done")


if __name__ == "__main__":
    main()
