"""Chronological Elo with independent Poisson scoring and frozen-strength simulations."""

import numpy as np
from scipy.special import gammaln
from scipy.stats import skellam


def means(diff, rate):
    scale = np.exp(np.clip(np.asarray(diff) * 0.0017, -1.15, 1.15))
    return rate * scale, rate / scale


def probabilities(diff, rate):
    a, b = means(diff, rate)
    return np.column_stack(
        [skellam.sf(0, a, b), skellam.pmf(0, a, b), skellam.cdf(-1, a, b)]
    )


def replay(rows, k, bonus):
    ratings = {}
    history = []
    margins = []
    previous = None
    for match, league, year, day, time, h, a, x, y in rows:
        if year != previous:
            avg = np.mean(list(ratings.values())) if ratings else 1500.0
            ratings = {t: ratings.get(t, avg) for t in roster(rows, year)}
            previous = year
        rh, ra = ratings[h], ratings[a]
        diff = rh - ra + bonus
        delta = (
            k
            * (1 + 0.5 * np.log1p(abs(x - y)))
            * ((1 if x > y else 0.5 if x == y else 0) - 1 / (1 + 10 ** (-diff / 400)))
        )
        ratings[h] += delta
        ratings[a] -= delta
        history.extend([(h, match, rh, ratings[h], k), (a, match, ra, ratings[a], k)])
        margins.append(diff)
    return history, np.array(margins)


def roster(rows, year):
    return {t for r in rows if r[2] == year for t in r[5:7]}


def outcomes(rows):
    return np.array([[x > y, x == y, x < y] for *_, x, y in rows], float)


def brier(p, y):
    return ((p - y) ** 2).sum(axis=1)


def fit(rows):
    train = [r for r in rows if r[2] <= 2018]
    rate = np.mean([v for r in train for v in r[-2:]]) * 0.97
    actual = outcomes(train)

    def loss(k, b):
        return brier(probabilities(replay(train, k, b)[1], rate), actual).mean()

    _, k, bonus = min((loss(k, b), k, b) for k in [12, 20, 28] for b in [30, 55, 80])
    hist, diff = replay(rows, k, bonus)
    prob = probabilities(diff, rate)
    y = outcomes(rows)
    preds = [
        (r[0], *p, m, n, bonus, rate)
        for r, p, m, n in zip(rows, prob, brier(prob, y), brier(actual.mean(axis=0), y))
    ]
    return hist, preds


def simulate(args):
    """Use only ratings known at cutoff. A postponed fixture remains unplayed."""
    rows, opening, after, bonus, rate, n, day = args
    league, year = rows[0][1:3]
    teams = sorted(roster(rows, year))
    idx = {t: i for i, t in enumerate(teams)}
    rng = np.random.default_rng(year * 1000 + day + 100 * int(league[-1]))
    # End of the nominal round, capped before the first later round begins.
    cutoff = min([r[4] for r in rows if r[3] > day], default="9999")
    known = [r for r in rows if r[3] <= day and r[4] < cutoff]
    ratings = opening.copy()
    base = np.zeros((3, len(teams)), np.int32)
    unknown = []
    for match, _, _, md, time, h, a, x, y in rows:
        if md > day or time >= cutoff:
            unknown.append((h, a))
            continue
        ratings[h], ratings[a] = after[match]
        base[:, idx[h]] += [3 * (x > y) + (x == y), x - y, x]
        base[:, idx[a]] += [3 * (x < y) + (x == y), y - x, y]
    points, gd, gf = np.repeat(base[:, :, None], n, axis=2)
    for h, a in unknown:
        mu, mv = means(ratings[h] - ratings[a] + bonus, rate)
        x = rng.poisson(mu, n).astype("i")
        y = rng.poisson(mv, n).astype("i")
        i, j = idx[h], idx[a]
        points[i] += 3 * (x > y) + (x == y)
        points[j] += 3 * (x < y) + (x == y)
        gd[i] += x - y
        gd[j] += y - x
        gf[i] += x
        gf[j] += y
    order = np.lexsort((rng.random(points.shape), -gf, -gd, -points), axis=0)

    def share(v):
        return np.bincount(v.ravel(), minlength=len(teams)) / n

    return [
        (league, year, day, t, p, w, f, r, n)
        for t, p, w, f, r in zip(
            teams,
            points.mean(axis=1),
            share(order[:1]),
            share(order[:4]),
            share(order[-3:]),
        )
    ]


def jobs(rows, hist, preds, n=10000):
    after = {hist[i][1]: (hist[i][3], hist[i + 1][3]) for i in range(0, len(hist), 2)}
    for year in sorted({r[2] for r in rows}):
        season = [r for r in rows if r[2] == year]
        if len(season) != 306 or len(roster(season, year)) != 18:
            continue
        opening = {}
        ids = {r[0] for r in season}
        for t, m, b, _, _ in hist:
            if m in ids:
                opening.setdefault(t, b)
        for day in range(1, 35):
            yield season, opening, after, preds[0][-2], preds[0][-1], n, day
