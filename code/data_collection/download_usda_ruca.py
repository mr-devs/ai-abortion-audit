"""
Purpose:
    Download the USDA Economic Research Service's (ERS) 2020 Rural-Urban
    Commuting Area (RUCA) codes for census tracts.

Notes:
    Why this file:
    - RUCA codes classify each census tract from metropolitan core (1) to rural
      (10), using the tract's urbanization (2020 Census urban areas) and its
      commuting flows (2017-2021 ACS). Tracts are much smaller than counties,
      so RUCA codes separate rural and urban territory more finely than
      county-based classifications (e.g. OMB metro/micro status).
    - RUCA codes are defined for tracts, not places. This file is downloaded
      only; nothing in the project uses it yet.

    How we got the URL:
    - Landing page:
        - https://www.ers.usda.gov/data-products/rural-urban-commuting-area-codes
    - That page (last updated 12/9/2025, as of December 7 2026) links the
      2020 census tract file as both .xlsx and .csv; we take the .csv. The
      page also links a ZIP code version, not downloaded.
    - Code definitions and methods are on the documentation page:
        - https://www.ers.usda.gov/data-products/rural-urban-commuting-area-codes/documentation

    Encoding:
    - ERS serves the CSV encoded as latin-1 (it is not valid UTF-8; e.g. the
      "ñ" in "Cañon City" is byte 0xf1). The only non-ASCII characters are
      accented letters in Puerto Rico names and "Cañon City", and the file has
      no bytes in 0x80-0x9f, so latin-1 and Windows-1252 decode it the same.
      It is decoded as latin-1 and saved as UTF-8, as the Census population
      file is.

    Tract codes:
    - Each row is a 2020 census tract. TractFIPS20 is unique.
    - TractFIPS23 is the tract's code after Connecticut replaced its counties
      with planning regions in 2022; it matches 2023-and-later TIGER files
      (e.g. the 2025 files used elsewhere in the project). Outside Connecticut
      it equals TractFIPS20. Four Connecticut tracts that are entirely water
      (PrimaryRUCA 99, population 0) have no TractFIPS23.

    No re-downloads:
    - The filename gets the date and time of the download, for posterity.
    - If an earlier download exists (with any timestamp), the script logs a
      warning and ends; delete the existing file to download it again.

Input:
    - None. The URL is a constant below.

    Usage (from anywhere):
        uv run python code/data_collection/download_usda_ruca.py

Output:
    - data/raw/usda/2020-rural-urban-commuting-area-codes-census-tracts_<YYYY-MM-DD_HHMMSS>.csv:
      the ERS file, UTF-8, one row per 2020 census tract (85,528 rows in the
      2025 release, covering the 50 states, DC, and Puerto Rico). Columns:
        - TractFIPS23, CountyFIPS23, CountyCode23, CountyName23 (str): tract
          and county codes and county name as of 2023 (Connecticut planning
          regions; otherwise the same as the 2020 columns).
        - TractFIPS20 (str): 11-digit 2020 tract GEOID (state + county +
          tract).
        - TractCode20, TractName20 (str): 6-digit tract code and tract name.
        - CountyFIPS20, CountyCode20, CountyName20 (str): 2020 county.
        - StateFIPS20, StateName20 (str): state.
        - UrbanAreaCode20, UrbanAreaName20 (str): the 2020 Census urban area
          of the tract's urban core; empty for tracts not in a core.
        - UrbanCore (int): 1 if the tract is in an urban core, else 0.
        - UrbanCoreType (str): "Metro core", "Micro core", "Small town core",
          or "Rural".
        - PrimaryRUCA (int): primary RUCA code, 1-10 (99 = water, not coded):
          1-3 metropolitan (core, high commuting, low commuting), 4-6
          micropolitan, 7-9 small town, 10 rural.
        - PrimaryRUCADescription (str): its label.
        - PrimaryDestinationCode, PrimaryDestinationName (str): destination of
          the tract's largest commuting flow.
        - SecondaryRUCA (str), SecondaryRUCADescription (str): secondary RUCA
          code, which marks a strong second commuting flow to a larger core.
        - SecondaryDestinationCode, SecondaryDestinationName (str): destination
          of the second-largest commuting flow.
        - Population (int): 2020 Census tract population.
        - LandArea (float): land area, square miles.
        - PopDensity (float): people per square mile.
    - data/logs/download_usda_ruca/<YYYY-MM-DD>.log: run log (appended).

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
    "https://www.ers.usda.gov/media/5443/"
    "2020-rural-urban-commuting-area-codes-census-tracts.csv"
)
STEM = "2020-rural-urban-commuting-area-codes-census-tracts"
SUFFIX = ".csv"
SOURCE_ENCODING = "latin-1"
OUTPUT_DIR = Path("../../data/raw/usda")
LOG_DIR = Path("../../data/logs/download_usda_ruca")
REQUEST_TIMEOUT_SECONDS = 120


def main():
    """
    Download the file unless an earlier download of it already exists.
    """
    log_file = LOG_DIR / f"{datetime.now().strftime('%Y-%m-%d')}.log"
    logger = setup_logging(
        log_level="INFO", log_file=str(log_file), console_output=True, append_mode=True
    )
    logger.info("Downloading USDA ERS 2020 RUCA codes for census tracts")

    existing = find_existing_downloads(OUTPUT_DIR, STEM, SUFFIX)
    if existing:
        logger.warning(
            f"{STEM}{SUFFIX} already exists: {', '.join(str(p) for p in existing)}. "
            "Delete the existing file if you want to re-download it. Ending."
        )
        return

    response = requests.get(URL, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    logger.info(
        f"Downloaded {URL} ({len(response.content):,} bytes; "
        f"Last-Modified: {response.headers.get('Last-Modified', 'not given')})"
    )

    out_path = timestamped_path(OUTPUT_DIR, STEM, SUFFIX)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # newline="" writes the line endings exactly as ERS sent them.
    text = response.content.decode(SOURCE_ENCODING)
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    logger.info(f"Saved {out_path}")

    logger.info("Done")


if __name__ == "__main__":
    main()
