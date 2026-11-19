"""
Unit tests for the size-stratified city sample in toolkit.city_sampling: size
classes, the random draw order within each state and size class, sampling
weights, and the weighted median.

The inputs are small inline examples, so the tests do not depend on the data
directory.

Run with: uv run pytest code/tests
"""

import pandas as pd
import pytest

from toolkit.city_sampling import (
    SIZE_CLASSES,
    add_draw_order,
    add_sampling_weights,
    assign_size_class,
    cell_sizes,
    sizes_in_words,
    weighted_median,
)


def make_places():
    """Return two states: Texas with 5 small and 2 large places, Utah with 3 small."""
    return pd.DataFrame(
        {
            "geoid": [f"{i:07d}" for i in range(10)],
            "state_abbr": ["TX"] * 7 + ["UT"] * 3,
            "size_class": ["small"] * 5 + ["large"] * 2 + ["small"] * 3,
        }
    )


def test_size_class_boundaries():
    population = pd.Series([1, 2_499, 2_500, 49_999, 50_000, 8_000_000])
    assert assign_size_class(population).tolist() == [
        "small",
        "small",
        "medium",
        "medium",
        "large",
        "large",
    ]


def test_draw_order_numbers_each_cell_from_one():
    ordered = add_draw_order(make_places(), seed=0)
    for _, cell in ordered.groupby(["state_abbr", "size_class"]):
        assert sorted(cell["draw_order"]) == list(range(1, len(cell) + 1))


def test_draw_order_is_reproducible_and_ignores_row_order():
    places = make_places()
    first = add_draw_order(places, seed=3)
    again = add_draw_order(places.sample(frac=1, random_state=1), seed=3)
    assert first["draw_order"].tolist() == again["draw_order"].tolist()
    other_seed = add_draw_order(places, seed=4)
    assert first["draw_order"].tolist() != other_seed["draw_order"].tolist()


def test_samples_are_nested_and_small_cells_give_all_places():
    ordered = add_draw_order(make_places(), seed=0)
    sample_2 = set(ordered.loc[ordered["draw_order"] <= 2, "geoid"])
    sample_3 = set(ordered.loc[ordered["draw_order"] <= 3, "geoid"])
    assert sample_2 <= sample_3
    # TX small gives 3 of 5, TX large its 2, UT small its 3.
    assert len(sample_3) == 3 + 2 + 3


def test_weights_sum_to_the_number_of_places():
    ordered = add_sampling_weights(add_draw_order(make_places(), seed=0), m=2)
    tx_small = ordered[(ordered["state_abbr"] == "TX") & (ordered["size_class"] == "small")]
    assert (tx_small["weight"] == 5 / 2).all()
    # A cell smaller than m is taken whole, so each place stands for itself.
    assert (ordered.loc[ordered["size_class"] == "large", "weight"] == 1).all()
    sample = ordered[ordered["draw_order"] <= 2]
    assert sample["weight"].sum() == pytest.approx(len(ordered))


def test_weighted_median():
    values = pd.Series([10.0, 20.0, 30.0])
    assert weighted_median(values, pd.Series([1, 1, 1])) == 20
    # The heavy weight on 30 pulls the median to it.
    assert weighted_median(values, pd.Series([1, 1, 5])) == 30
    # Missing values are ignored, with their weights.
    assert weighted_median(pd.Series([10.0, None, 30.0]), pd.Series([1, 100, 1])) == 10
    assert pd.isna(weighted_median(pd.Series([None, None], dtype=float), pd.Series([1, 1])))


def test_cell_sizes_counts_every_cell_and_keeps_empty_ones():
    sizes = cell_sizes(make_places())
    assert list(sizes.columns) == SIZE_CLASSES
    assert sizes.loc["TX"].to_dict() == {"small": 5, "medium": 0, "large": 2}
    # Utah has no large place, and no state has a medium one: both are 0.
    assert sizes.loc["UT"].to_dict() == {"small": 3, "medium": 0, "large": 0}


def test_sizes_in_words():
    assert sizes_in_words([3, 5, 7]) == "3, 5, and 7"
    assert sizes_in_words([3, 5]) == "3 and 5"
    assert sizes_in_words([4]) == "4"
    assert sizes_in_words([1, 2, 3, 4]) == "1, 2, 3, and 4"
