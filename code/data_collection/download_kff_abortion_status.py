"""
Purpose:
    Download the state data behind KFF's "Status of Abortion Laws in the United
    States" map (Datawrapper chart Q43DW, version 165), from KFF's Abortion in
    the U.S. Dashboard.

Notes:
    Source:
    - Source page:
        - https://www.kff.org/womens-health-policy/abortion-in-the-u-s-dashboard/
    - The map on that page is a Datawrapper chart embedded from
      https://datawrapper.dwcdn.net/Q43DW/165/. Version 165 is titled "Status
      of Abortion Laws in the United States as of November 16, 2026" and was
      published 2026-11-16T23:56:24Z. KFF republishes the chart when laws
      change, and each publish gets a new version number.
    - Every published Datawrapper chart serves its data at
      <chart URL>/dataset.csv. The chart's settings (embedded in the chart
      page) show the data was uploaded as this CSV ("upload-method": "upload"),
      with no external data source and no edits applied in the Datawrapper
      editor ("changes": []), so this CSV is the data the map shows.
    - The chart page is also saved, as served, because it records the
      chart's title (with its "as of" date), publish time, source line, and
      notes.

    Version:
    - The URL is pinned to version 165 so the script always fetches the same
      data. https://datawrapper.dwcdn.net/Q43DW/ always redirects to the latest
      version; the script reads that redirect and logs a warning if a newer
      version exists. To download it, change CHART_VERSION. Each version's
      files have their own names, so an earlier version is never overwritten.
    - The chart's accessibility description (aria-description in the chart
      page) is free text that KFF does not always update: in version 165 it
      still lists Wyoming's 6-week limit, which the CSV's Wyoming row says a
      court blocked on April 24, 2026. Use the CSV, not that description.

    No re-downloads:
    - Each file's name gets the chart version and the date and time of the
      download. Before downloading, the script looks for an earlier download
      of the same version (any timestamp). If one exists, it logs a warning
      and skips that file; delete the existing file to download it again.

    Checks:
    - Logs a warning unless the CSV has exactly the columns State, Status of
      Abortion, and Notes, and 51 rows (50 states + DC).

Input:
    - None. The chart ID and version are constants below.

    Usage (from anywhere):
        uv run python code/data_collection/download_kff_abortion_status.py

Output:
    - data/raw/kff/kff_abortion_status_Q43DW-v165_<YYYY-MM-DD_HHMMSS>.csv: the
      chart's data, saved byte for byte (UTF-8, as served). One row per state
      and DC, with columns:
        - State (str): state name, e.g. "Alabama"; DC is "District of
          Columbia".
        - Status of Abortion (str): KFF's category, e.g. "Abortion banned",
          "Gestational limit between 6 and 12 weeks LMP", "Gestational limit
          between 18 and 22 weeks LMP", "Gestational limit at or near
          viability", "No gestational limits".
        - Notes (str): KFF's note on the state's current limit and recent
          court and legislative events; contains HTML (<br>, <a> links) and
          line breaks inside quoted fields.
    - data/raw/kff/kff_abortion_status_Q43DW-v165_<YYYY-MM-DD_HHMMSS>.html:
      the Datawrapper chart page, saved byte for byte.
    - data/logs/download_kff_abortion_status/<YYYY-MM-DD>.log: run log
      (appended).

Author: Matthew DeVerna
"""

import csv
import io
import os
import re
from datetime import datetime
from pathlib import Path

import requests

from toolkit.utils import find_existing_downloads, setup_logging, timestamped_path

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
CHART_ID = "Q43DW"
CHART_VERSION = 165
CHART_BASE_URL = f"https://datawrapper.dwcdn.net/{CHART_ID}"
CHART_URL = f"{CHART_BASE_URL}/{CHART_VERSION}/"
DATA_URL = f"{CHART_URL}dataset.csv"
STEM = f"kff_abortion_status_{CHART_ID}-v{CHART_VERSION}"
OUTPUT_DIR = Path("../../data/raw/kff")
LOG_DIR = Path("../../data/logs/download_kff_abortion_status")
REQUEST_TIMEOUT_SECONDS = 60

EXPECTED_COLUMNS = ["State", "Status of Abortion", "Notes"]
EXPECTED_ROWS = 51  # 50 states + DC

# One entry per file: the URL and the extension. Both are saved byte for byte.
DOWNLOADS = [
    {"url": DATA_URL, "suffix": ".csv"},
    {"url": CHART_URL, "suffix": ".html"},
]


def fetch(url, logger):
    """
    GET a URL and return its body as bytes.

    Parameters
    ----------
    url : str
        URL to request.
    logger : logging.Logger
        Logger for progress messages.

    Returns
    -------
    bytes
        The response body.
    """
    response = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    logger.info(
        f"Downloaded {url} ({len(response.content):,} bytes; "
        f"Last-Modified: {response.headers.get('Last-Modified', 'not given')})"
    )
    return response.content


def check_latest_version(logger):
    """
    Log a warning if the chart has a published version newer than CHART_VERSION.

    The unversioned chart URL serves a small page that redirects to the latest
    version (e.g. ".../Q43DW/165/"); the version is read from that redirect.

    Parameters
    ----------
    logger : logging.Logger
        Logger for progress messages.
    """
    response = requests.get(f"{CHART_BASE_URL}/", timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    versions = re.findall(rf"{CHART_ID}/(\d+)/", response.text)
    if not versions:
        logger.warning(
            "Could not read the latest chart version from the redirect page."
        )
        return
    latest = max(int(v) for v in versions)
    if latest > CHART_VERSION:
        logger.warning(
            f"Chart {CHART_ID} has a newer version ({latest}) than the one "
            f"downloaded ({CHART_VERSION}). Change CHART_VERSION to download it."
        )
    else:
        logger.info(f"Version {CHART_VERSION} is the latest published version.")


def check_csv(content, logger):
    """
    Log a warning if the CSV's columns or row count are not as expected.

    Parameters
    ----------
    content : bytes
        The downloaded CSV.
    logger : logging.Logger
        Logger for progress messages.
    """
    rows = list(csv.reader(io.StringIO(content.decode("utf-8"))))
    header, body = rows[0], rows[1:]
    if header != EXPECTED_COLUMNS:
        logger.warning(f"Unexpected columns: {header} (expected {EXPECTED_COLUMNS}).")
    if len(body) != EXPECTED_ROWS:
        logger.warning(f"Got {len(body)} rows (expected {EXPECTED_ROWS}).")
    else:
        logger.info(f"CSV has the expected columns and {EXPECTED_ROWS} rows.")


def main():
    """
    Download the chart's CSV and page unless this version was already downloaded.
    """
    log_file = LOG_DIR / f"{datetime.now().strftime('%Y-%m-%d')}.log"
    logger = setup_logging(
        log_level="INFO", log_file=str(log_file), console_output=True, append_mode=True
    )
    logger.info(
        f"Downloading KFF abortion status chart {CHART_ID}, version {CHART_VERSION}"
    )
    check_latest_version(logger)

    for item in DOWNLOADS:
        existing = find_existing_downloads(OUTPUT_DIR, STEM, item["suffix"])
        if existing:
            logger.warning(
                f"{STEM}{item['suffix']} already exists: "
                f"{', '.join(str(p) for p in existing)}. "
                "Delete the existing file if you want to re-download it. Skipping."
            )
            continue
        content = fetch(item["url"], logger)
        if item["suffix"] == ".csv":
            check_csv(content, logger)
        out_path = timestamped_path(OUTPUT_DIR, STEM, item["suffix"])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(content)
        logger.info(f"Saved {out_path}")

    logger.info("Done")


if __name__ == "__main__":
    main()
