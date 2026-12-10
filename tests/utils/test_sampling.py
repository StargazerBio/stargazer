"""Tests for the order-invariant capped sample."""

import random

import pytest

from stargazer.utils.sampling import capped_sample

NAMES = [f"AAACCC{i:02d}-1" for i in range(20)]
EXPECTED_SEED_7 = [2, 3, 11, 15, 18]


def test_literal_indices_for_a_fixed_seed():
    """The sample is a fixed function of the names and the seed."""
    assert capped_sample(NAMES, 5, seed=7) == EXPECTED_SEED_7
    assert capped_sample(NAMES, 5, seed=8) != EXPECTED_SEED_7


def test_order_invariant():
    """The same set of names selects the same names in any order."""
    chosen = {NAMES[i] for i in capped_sample(NAMES, 5, seed=7)}
    shuffled = NAMES[:]
    random.Random(1).shuffle(shuffled)

    assert {shuffled[i] for i in capped_sample(shuffled, 5, seed=7)} == chosen


def test_indices_ascend():
    """Indices come back by position, not by rank."""
    picked = capped_sample(NAMES, 8, seed=3)
    assert picked == sorted(picked)
    assert len(picked) == 8


@pytest.mark.parametrize("cap", [20, 21, 1000])
def test_cap_at_or_over_length_returns_all(cap):
    """Nothing is dropped when the cap covers every name."""
    assert capped_sample(NAMES, cap, seed=7) == list(range(20))


@pytest.mark.parametrize("cap", [0, -1])
def test_cap_below_one_raises(cap):
    """A cap under one is refused."""
    with pytest.raises(ValueError, match="cap"):
        capped_sample(NAMES, cap, seed=7)


def test_duplicate_names_raise():
    """Duplicates would make the sample order-dependent, so they are refused."""
    with pytest.raises(ValueError, match="duplicate"):
        capped_sample(["a", "b", "a"], 2, seed=7)
