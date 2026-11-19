"""
Functions for the size-stratified random sample of cities: population size
classes, cell sizes, random draw order within each state and size class, sampling weights,
and weighted summaries.
"""

import numpy as np
import pandas as pd

#: Population size classes, the same in every state. A place belongs to the
#: first class whose upper bound (inclusive) is at or above its population.
#: 2,500 and 50,000 are the Census Bureau's 2010 urban-area thresholds: an area
#: needed at least 2,500 people to be urban, "urban clusters" had 2,500 to
#: 49,999 people, and "urbanized areas" 50,000 or more
#: (https://www.census.gov/programs-surveys/geography/guidance/geo-areas/urban-rural/2010-urban-rural.html).
#: The Census applied them to built-up urban areas; here they are applied to
#: each place's own population. The 2020 Census criteria differ.
SIZE_CLASS_UPPER_BOUNDS = {
    "small": 2_499,  # fewer than 2,500 people
    "medium": 49_999,  # 2,500 to 49,999 people
    "large": float("inf"),  # 50,000 people or more
}

#: Size classes from smallest to largest.
SIZE_CLASSES = list(SIZE_CLASS_UPPER_BOUNDS)

#: Seed of the study's city sample. An arbitrary number (the date the design
#: was chosen, 2026-11-18), fixed before any draw was looked at. It must not be
#: changed to get a "better" sample. Every script that needs the study's sample
#: at another size uses this seed, so the samples are nested: the sample of 7
#: cities per cell holds every city of the sample of 5.
SAMPLE_SEED = 20261118

#: The number of cities per cell of the study's sample (the "headline" size),
#: and the sizes it is compared with when weighing cost against coverage.
HEADLINE_SIZE = 5
COMPARED_SIZES = [3, 5, 7]

#: Number of times the sample is redrawn (with seeds 0, 1, ...) to measure how
#: much a result depends on which cities happen to be drawn.
N_DRAWS = 200

#: The columns that define a cell of the size-stratified design: one size class
#: in one state. A simple random sample within each state uses ["state_abbr"].
STRATIFIED_CELLS = ["state_abbr", "size_class"]


def assign_size_class(population):
    """
    Return the size class of each place from its population.

    Parameters
    ----------
    population : pandas.Series
        Population of each place (at least 1).

    Returns
    -------
    pandas.Series
        "small", "medium", or "large" (see SIZE_CLASS_UPPER_BOUNDS), with the
        same index as `population`.
    """
    edges = [0] + list(SIZE_CLASS_UPPER_BOUNDS.values())
    # Bins are (lower, upper], so a population equal to an upper bound falls in
    # that bound's class.
    classes = pd.cut(population, bins=edges, labels=SIZE_CLASSES)
    return classes.astype(str)


def sizes_in_words(sizes=None):
    """
    Return a list of sample sizes as it is written in a sentence.

    Parameters
    ----------
    sizes : list of int, optional
        The sizes; COMPARED_SIZES if not given.

    Returns
    -------
    str
        For example "3, 5, and 7" (or "3 and 5" for two sizes).
    """
    words = [str(size) for size in (COMPARED_SIZES if sizes is None else sizes)]
    if len(words) <= 2:
        return " and ".join(words)
    return ", ".join(words[:-1]) + f", and {words[-1]}"


def cell_sizes(places):
    """
    Count the eligible places in every state and size class.

    Parameters
    ----------
    places : pandas.DataFrame
        Places with state_abbr and size_class.

    Returns
    -------
    pandas.DataFrame
        One row per state and one column per size class (small to large),
        with 0 for an empty cell.
    """
    return (
        places.groupby(STRATIFIED_CELLS)
        .size()
        .unstack(fill_value=0)
        .reindex(columns=SIZE_CLASSES, fill_value=0)
    )


def add_draw_order(places, seed, cells=STRATIFIED_CELLS):
    """
    Add the order in which each place is drawn within its cell.

    A cell is a group of places sampled separately: by default one size class
    in one state (STRATIFIED_CELLS). The sample of m cities per cell is the
    rows with draw_order <= m. Because one random order serves every m, the samples are
    nested: the sample for m + 1 is the sample for m plus one more city per
    cell. A cell with fewer than m places contributes all of them.

    Parameters
    ----------
    places : pandas.DataFrame
        One row per place, with geoid and the columns in `cells`.
    seed : int
        Seed of the random number generator; the same seed and places always
        give the same order.
    cells : list of str
        The columns that define a cell.

    Returns
    -------
    pandas.DataFrame
        A copy of `places`, sorted by geoid, with draw_order (int, 1 = drawn
        first, numbered separately within each cell).
    """
    # Sort first so the result does not depend on the order of the input rows.
    places = places.sort_values("geoid").reset_index(drop=True)
    rng = np.random.default_rng(seed)
    places["_random"] = rng.random(len(places))
    # Every ordering of a cell's places is equally likely, so the first m are
    # a simple random sample of the cell.
    places["draw_order"] = (
        places.groupby(cells)["_random"]
        .rank(method="first")
        .astype(int)
    )
    return places.drop(columns="_random")


def add_sampling_weights(places, m, cells=STRATIFIED_CELLS):
    """
    Add each place's sampling weight for a sample of m cities per cell.

    A cell is by default one size class in one state. With N places in the cell and
    n = min(m, N) of them sampled at random, each sampled place stands for
    N / n places of its cell, so its weight is N / n. Weighted by this, the
    sample estimates quantities for all eligible places.

    Parameters
    ----------
    places : pandas.DataFrame
        One row per eligible place, with state_abbr and size_class. It must
        hold every eligible place, not only the sampled ones, so that cell
        sizes are correct.
    m : int
        Cities sampled per cell.
    cells : list of str
        The columns that define a cell.

    Returns
    -------
    pandas.DataFrame
        A copy of `places` with cell_size (N) and weight (N / min(m, N)).
    """
    places = places.copy()
    places["cell_size"] = places.groupby(cells)[cells[0]].transform("size")
    places["weight"] = places["cell_size"] / places["cell_size"].clip(upper=m)
    return places


def weighted_median(values, weights):
    """
    Return the weighted median of a set of values, ignoring missing values.

    The weighted median is the smallest value at which the running total of
    the weights, taken in order of the values, reaches half of the total
    weight. With equal weights it is the lower of the two middle values when
    the count is even (it does not average them).

    Parameters
    ----------
    values : pandas.Series
        The values.
    weights : pandas.Series
        One non-negative weight per value, aligned with `values`.

    Returns
    -------
    float
        The weighted median; NaN if there are no values.
    """
    present = values.notna()
    values, weights = values[present], weights[present]
    if values.empty:
        return float("nan")
    order = np.argsort(values.to_numpy(), kind="stable")
    sorted_values = values.to_numpy()[order]
    running_total = np.cumsum(weights.to_numpy()[order])
    position = np.searchsorted(running_total, running_total[-1] / 2)
    return float(sorted_values[position])
