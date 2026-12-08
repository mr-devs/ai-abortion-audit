"""
Straight-line distance from places to the nearest of a set of states, used by the matched city
sample to split cities into those near and far from a state where abortion is legal.
"""

import geopandas as gpd
import numpy as np

#: Equal-area projection for the contiguous US (NAD83 / Conus Albers), in meters. Distance
#: error is under about 1% across the contiguous states, where every ban and restricted state
#: is. Alaska and Hawaii are distorted, but a point inside a state is 0 from it in any
#: projection.
DISTANCE_CRS = "EPSG:5070"
METERS_PER_MILE = 1609.344


def miles_to_states(lat, lon, states, state_fips):
    """
    Return the straight-line distance in miles from each point to the nearest of some states.

    The distance is to the nearest point of the states' outlines (0 for a point inside one of
    them). It may cross water or other states and is not a driving distance.

    Parameters
    ----------
    lat, lon : array-like of float
        Points in decimal degrees (NAD83/WGS84); missing values give NaN.
    states : geopandas.GeoDataFrame
        State outlines with a STATEFP column (two-digit FIPS code) and a CRS.
    state_fips : collection of str
        FIPS codes of the states to measure to.

    Returns
    -------
    numpy.ndarray
        Miles from each point to the nearest of the states.

    Raises
    ------
    ValueError
        If none of `state_fips` is in `states`.
    """
    target = states[states["STATEFP"].isin(set(state_fips))]
    if target.empty:
        raise ValueError("None of the requested states is in the outlines")
    target = target.to_crs(DISTANCE_CRS).union_all()
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    points = gpd.GeoSeries(gpd.points_from_xy(lon, lat), crs="EPSG:4326")
    meters = points.to_crs(DISTANCE_CRS).distance(target).to_numpy(dtype=float, copy=True)
    meters[np.isnan(lat) | np.isnan(lon)] = np.nan
    return meters / METERS_PER_MILE
