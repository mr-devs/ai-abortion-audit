"""
Turns shapely outlines (e.g. Census state boundaries) into the small, rounded GeoJSON coordinates
the interactive pages draw with D3.
"""

from shapely.geometry import mapping
from shapely.geometry.polygon import orient


def simplified_multipolygon(outline, simplify_degrees, min_part_sq_degrees, coord_decimals):
    """
    Return the simplified coordinates of an outline as GeoJSON MultiPolygon coordinates.

    The outline is simplified, its largest part (the mainland) is kept with every other part
    (island) at least `min_part_sq_degrees` in area. Outer rings are wound clockwise and holes
    counter-clockwise, the order D3's spherical geometry expects (shapely's counter-clockwise
    outer rings would make D3 fill the rest of the globe).

    Parameters
    ----------
    outline : shapely.geometry.Polygon or shapely.geometry.MultiPolygon
        The outline, in longitude and latitude degrees.
    simplify_degrees : float
        Tolerance passed to shapely's simplify().
    min_part_sq_degrees : float
        The smallest area, in square degrees, of a part kept besides the largest.
    coord_decimals : int
        Decimal places each coordinate is rounded to.

    Returns
    -------
    list
        MultiPolygon coordinates: a list of polygons, each a list of rings, each a list of
        [longitude, latitude] pairs.
    """
    outline = outline.simplify(simplify_degrees)
    parts = list(getattr(outline, "geoms", [outline]))
    largest = max(parts, key=lambda part: part.area)
    # Keep the mainland and every island big enough to see.
    parts = [part for part in parts if part is largest or part.area >= min_part_sq_degrees]
    polygons = []
    for part in parts:
        # Clockwise outer ring, as D3 expects.
        geometry = mapping(orient(part, sign=-1.0))
        polygons.append(
            [
                [[round(lon, coord_decimals), round(lat, coord_decimals)] for lon, lat in ring]
                for ring in geometry["coordinates"]
            ]
        )
    return polygons
