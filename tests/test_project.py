from src.transform import scores, utc, read
from src.model import replay, probabilities, brier, means, simulate
from src.db import execute
import numpy as np
import pytest


def test_legacy():
    assert read("bl2", 2010)["fact_match"][0][9:11] == (3, 2)


def test_result():
    assert read("bl1", 2024)["fact_match"][0][7:11] == (0, 2, 2, 3)


def test_missing():
    assert scores({"matchResults": []}) == (None,) * 4


def test_time():
    assert utc("2020-07-10T12:00:00") == "2020-07-10T10:00:00+00:00"


def test_missing_clock():
    assert utc(None) is None


def test_probability():
    assert np.allclose(probabilities([-500, 0, 500], 1.4).sum(axis=1), 1)


def test_symmetric():
    assert np.isclose(*probabilities(0, 1.3)[0, ::2])


def test_brier():
    assert brier(np.array([[1, 0, 0]]), np.array([[0, 0, 1]]))[0] == 2


def test_scoring():
    assert means(70, 1.4)[0] > means(70, 1.4)[1]


def test_sql():
    q = "select sum(case when gf>ga then 3 when gf=ga then 1 else 0 end) pts from (values(1,0),(1,1),(1,2)) games(gf,ga)"
    assert int(execute(q, True)[0]["pts"]) == 4


def sample():
    return [(i, "bl1", 2020, i, str(i), 1, 2, 2, 1) for i in [1, 2, 3]]


def test_no_future():
    games = sample()
    first = replay(games, 20, 50)
    games[1] = games[1][:-2] + (0, 6)
    changed = replay(games, 20, 50)
    assert (first[1][:2] == changed[1][:2]).all()
    assert first[1][2] != changed[1][2]


def test_zero_sum():
    history, _ = replay(sample(), 20, 50)
    assert np.isclose(history[-2][3] + history[-1][3], 3000)


def test_simulation_no_future_score():
    rows = sample()

    def run():
        return simulate((rows, {1: 1500, 2: 1500}, {1: (1510, 1490)}, 50, 1.4, 300, 1))

    s = run()
    rows[2] = rows[2][:-2] + (12, 0)
    assert s == run()
