# The README's promise: no training target uses data from after the forecast date.
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from walk_forward import GDP_LAG, walk_forward  # noqa: E402

INDEX = pd.period_range("1993Q1", "2020Q4", freq="Q")


@pytest.mark.parametrize("h", [1, 4, 20])
def test_no_training_target_is_published_after_the_origin(h):
    splits = list(walk_forward(INDEX, h, "2000Q1"))
    assert len(splits) == len(INDEX[INDEX >= pd.Period("2000Q1", freq="Q")])
    previous = 0
    for train, origin in splits:
        # the target of the last training row ends at t+h and is published gdp_lag later
        assert train.max() + h + GDP_LAG <= origin
        # purge drops exactly what's needed: the next row would not be known yet
        assert train.max() + 1 + h + GDP_LAG > origin
        # expanding window: always starts at the first quarter, one more row each step
        assert train[0] == INDEX[0]
        if previous:
            assert len(train) == previous + 1
        previous = len(train)


def test_gdp_lag_comes_from_publication_lags():
    assert GDP_LAG == 1
