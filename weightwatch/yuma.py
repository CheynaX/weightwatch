"""Yuma what-if simulator (simplified, documented model).

Model: per miner, consensus = stake-weighted kappa-quantile of validator
weights (kappa=0.5 is the median). Each validator's weights are clipped at
consensus; a validator's dividend share is proportional to
stake * sum(clipped weights) — the standard intuition for why copying the
median is profitable: the copier is never clipped. This is a *decision aid*
for subnet owners tuning kappa / commit-reveal, not a bit-exact replays of
subtensor's Yuma implementation; the README states the simplifications.

Scenarios: honest validators keep their weights; a synthetic median-copier
(with given stake share) copies the current consensus, optionally lagged
(commit-reveal period) and/or noised. We report the copier's dividend share
vs. an honest validator of equal stake — the "copying advantage" — across
kappa values, so an owner can see which knob actually bites.
"""
from __future__ import annotations

from .core import cosine


def kappa_consensus(vecs, stakes, kappa=0.5):
    miners = set()
    for v in vecs.values():
        miners |= v.keys()
    total = sum(stakes.get(u, 0.0) for u in vecs) or 1.0
    out = {}
    for m in miners:
        pairs = sorted((vecs[u].get(m, 0.0), stakes.get(u, 0.0)) for u in vecs)
        acc = 0.0
        for val, st in pairs:
            acc += st
            if acc >= kappa * total:
                out[m] = val
                break
    return {m: v for m, v in out.items() if v > 0}


def dividend_shares(vecs, stakes, kappa=0.5):
    """{uid: share} under clipping at kappa-consensus."""
    cons = kappa_consensus(vecs, stakes, kappa)
    raw = {}
    for uid, vec in vecs.items():
        clipped = sum(min(w, cons.get(m, 0.0)) for m, w in vec.items())
        raw[uid] = stakes.get(uid, 0.0) * clipped
    total = sum(raw.values()) or 1.0
    return {u: r / total for u, r in raw.items()}, cons


def copying_advantage(vecs, stakes, kappa=0.5, copier_stake_share=0.05,
                     lag_consensus=None, noise=0.0, seed=7):
    """Dividend share of a synthetic copier vs equal-stake honest average.

    lag_consensus: consensus from a previous tempo (commit-reveal effect);
    when given, the copier can only copy that stale vector.
    noise: multiplicative uniform noise on copied weights (camouflage).
    Returns dict with shares and advantage ratio (>1 = copying pays).
    """
    import random
    rng = random.Random(seed)
    total_stake = sum(stakes.values()) or 1.0
    copier_stake = copier_stake_share * total_stake
    _, cons_now = dividend_shares(vecs, stakes, kappa)
    source = lag_consensus if lag_consensus is not None else cons_now
    copier_vec = {m: w * (1 + rng.uniform(-noise, noise)) for m, w in source.items()}
    vecs2 = dict(vecs)
    stakes2 = dict(stakes)
    vecs2["__copier__"] = copier_vec
    stakes2["__copier__"] = copier_stake
    shares, _ = dividend_shares(vecs2, stakes2, kappa)
    honest_per_stake = [shares[u] / stakes[u] for u in vecs if stakes.get(u)]
    honest_avg = sum(honest_per_stake) / len(honest_per_stake) if honest_per_stake else 0
    copier_per_stake = shares["__copier__"] / copier_stake if copier_stake else 0
    return {
        "kappa": kappa,
        "copier_stake_share": copier_stake_share,
        "lagged": lag_consensus is not None,
        "noise": noise,
        "copier_dividend_share": round(shares["__copier__"], 6),
        "advantage_ratio": round(copier_per_stake / honest_avg, 4) if honest_avg else None,
        "copier_cosine_to_consensus": round(cosine(copier_vec, cons_now), 6),
    }


def sweep(vecs, stakes, lag_consensus=None):
    """Copying advantage across kappa x {fresh, lagged} x noise scenarios."""
    rows = []
    for kappa in (0.3, 0.5, 0.7):
        rows.append(copying_advantage(vecs, stakes, kappa=kappa))
        rows.append(copying_advantage(vecs, stakes, kappa=kappa, noise=0.05))
        if lag_consensus is not None:
            rows.append(copying_advantage(vecs, stakes, kappa=kappa,
                                          lag_consensus=lag_consensus))
    return rows
