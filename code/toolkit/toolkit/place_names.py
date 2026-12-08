"""
Turns official Census place names into the everyday names the matched city sample uses ("Houston
city" -> "Houston"), with hand-set overrides for consolidated governments and other names the rules
get wrong. The rules began as a copy of those in code/cleaning/select_state_cities.py and are kept
separate on purpose: changing the matched sample's names cannot change that script's outputs.
"""

import re

# Official Census name -> everyday name, where the general rules below would
# give the wrong answer. Keyed on the full official name.
CITY_NAME_OVERRIDES = {
    "Anaconda-Deer Lodge County": "Anaconda",
    "Athens-Clarke County unified government (balance)": "Athens",
    "Augusta-Richmond County consolidated government (balance)": "Augusta",
    "Boise City city": "Boise",
    "Butte-Silver Bow (balance)": "Butte",
    "Cusseta-Chattahoochee County unified government": "Cusseta",
    "Hartsville/Trousdale County": "Hartsville",
    "Islamorada, Village of Islands village": "Islamorada",
    "Lexington-Fayette urban county": "Lexington",
    "Louisville/Jefferson County metro government (balance)": "Louisville",
    "Lynchburg, Moore County metropolitan government": "Lynchburg",
    "Macon-Bibb County": "Macon",
    "Nashville-Davidson metropolitan government (balance)": "Nashville",
    "Palmer Town city": "Palmer",  # MA city that kept "Town" in its legal name
    "Urban Honolulu CDP": "Honolulu",
}

# Other patterns to remove from city names
BALANCE_PATTERN = re.compile(r"\s+\(balance\)$")
DESCRIPTOR_PATTERN = re.compile(
    r"\s+(?:city and borough|city|town|village|borough|municipality|corporation|CDP)$"
)
COMMON_NAME_PATTERN = re.compile(r"^.+\s+\((?P<common>[^()]+)\)$")
# Census wording that should never be left in a cleaned name.
LEFTOVER_PATTERN = re.compile(
    r"\b(?:city|town|village|borough|municipality|corporation|CDP|government"
    r"|county|County|balance)\b|[(),/]"
)


def clean_city_name(official_name):
    """
    Return the everyday name of a place from its official Census name.

    The rules, in order:
        1. CITY_NAME_OVERRIDES, set by hand.
        2. Otherwise, drop a trailing "(balance)" and the trailing legal descriptor (city, town,
           village, borough, CDP, ...).
        3. Then, for names of the form "Official (Common)", e.g. "San Buenaventura (Ventura)",
           keep the common name in parentheses.
    The Census capitalization is kept; str.title() would break names such as "McAllen".

    Parameters
    ----------
    official_name : str
        Census NAME, e.g. "Houston city" or "San Buenaventura (Ventura) city".

    Returns
    -------
    str
        The everyday name, e.g. "Houston" or "Ventura".
    """
    if official_name in CITY_NAME_OVERRIDES:
        return CITY_NAME_OVERRIDES[official_name]
    name = BALANCE_PATTERN.sub("", official_name)
    name = DESCRIPTOR_PATTERN.sub("", name)
    common = COMMON_NAME_PATTERN.match(name)
    if common:
        name = common.group("common")
    return name.strip()


def has_leftover_wording(clean_name):
    """
    Return True if a cleaned name is empty or still contains Census wording.

    Parameters
    ----------
    clean_name : str
        Output of clean_city_name().

    Returns
    -------
    bool
        True if the name needs an entry in CITY_NAME_OVERRIDES.
    """
    return clean_name == "" or bool(LEFTOVER_PATTERN.search(clean_name))
