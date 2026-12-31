"""Synthetic validation: inject known copiers, measure precision/recall.

Honest validators score miners from a shared latent quality signal plus
independent noise (so honest weights are correlated but not identical — the
hard, realistic case). Injected copiers: median-copier, lag-copier (copies
last tempo's consensus), peer-copier (copies the largest validator), and a
collusion cluster (3 validators sharing one copied vector + tiny noise).

Detector = evidence_score from core.py with a threshold; we sweep thresholds
and report precision/recall/F1 per copier type. Deterministic seeds.
"""
from __future__ import annotations

import random

from .core import cosine, evidence_score, replication_scores, stake_weighted_median


def _honest_vec(rng, quality, noise):
    vec = {}
    for m, q in quality.items():
        if rng.random() < 0.85:  # each honest validator rates most miners
            vec[m] = max(0.0, q * (1 + rng.gauss(0, noise)))
    return {m: w for m, w in vec.items() if w > 0.001}


def generate(seed=42, n_honest=14, n_miners=40, noise=0.35, tempos=6):
    """Returns (vecs, stakes, labels, lag_advantages) for the final tempo."""
    rng = random.Random(seed)
    quality = {m: rng.betavariate(2, 5) for m in range(n_miners)}
    stakes, labels = {}, {}
    honest_ids = list(range(n_honest))
    for u in honest_ids:
        stakes[u] = rng.uniform(0.5, 3.0)
        labels[u] = "honest"
    # evolve honest weights over tempos; quality drifts slowly
    history = []
    for t in range(tempos):
        quality = {m: min(1.0, max(0.0, q + rng.gauss(0, 0.03)))
                   for m, q in quality.items()}
        vecs = {u: _honest_vec(rng, quality, noise) for u in honest_ids}
        history.append((vecs, stake_weighted_median(vecs, stakes)))
    vecs, cons_now = history[-1]
    cons_prev = history[-2][1]
    biggest = max(honest_ids, key=lambda u: stakes[u])

    def add(uid, vec, label, stake=1.5):
        vecs[uid] = vec
        stakes[uid] = stake
        labels[uid] = label

    add(100, dict(cons_now), "median_copier")
    add(101, dict(cons_prev), "lag_copier")
    add(102, dict(vecs[biggest]), "peer_copier")
    for i in range(3):  # collusion cluster: same source, tiny camouflage noise
        add(110 + i, {m: w * (1 + rng.gauss(0, 0.01)) for m, w in cons_now.items()},
            "collusion")
    lag_adv = {u: cosine(v, cons_prev) - cosine(v, cons_now) for u, v in vecs.items()}
    return vecs, stakes, labels, lag_adv


def detect(vecs, stakes, lag_adv):
    """Evidence score per validator (exact-dup approximated by cosine>0.9999)."""
    repl = replication_scores(vecs, stakes)
    scores = {}
    for uid, vec in vecs.items():
        sims = [cosine(vec, o) for u, o in vecs.items() if u != uid]
        dup = 1 + sum(1 for s in sims if s > 0.9999)
        scores[uid] = evidence_score(max(sims) if sims else 0.0, dup,
                                     repl[uid], lag_adv.get(uid, 0.0))
    return scores


def evaluate(thresholds=(0.30, 0.40, 0.45, 0.50, 0.60), seeds=range(20), **gen_kw):
    """Aggregate precision/recall/F1 across seeds per threshold + per type."""
    agg = {t: {"tp": 0, "fp": 0, "fn": 0} for t in thresholds}
    per_type = {}
    for seed in seeds:
        vecs, stakes, labels, lag_adv = generate(seed=seed, **gen_kw)
        scores = detect(vecs, stakes, lag_adv)
        for t in thresholds:
            for uid, label in labels.items():
                flagged = scores[uid] >= t
                if label != "honest" and flagged:
                    agg[t]["tp"] += 1
                elif label == "honest" and flagged:
                    agg[t]["fp"] += 1
                elif label != "honest" and not flagged:
                    agg[t]["fn"] += 1
        t_mid = thresholds[len(thresholds) // 2]
        for uid, label in labels.items():
            d = per_type.setdefault(label, {"n": 0, "flagged": 0, "score_sum": 0.0})
            d["n"] += 1
            d["flagged"] += scores[uid] >= t_mid
            d["score_sum"] += scores[uid]
    rows = []
    for t in thresholds:
        tp, fp, fn = agg[t]["tp"], agg[t]["fp"], agg[t]["fn"]
        prec = tp / (tp + fp) if tp + fp else 1.0
        rec = tp / (tp + fn) if tp + fn else 1.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        rows.append({"threshold": t, "precision": round(prec, 4),
                     "recall": round(rec, 4), "f1": round(f1, 4),
                     "tp": tp, "fp": fp, "fn": fn})
    types = {k: {"n": v["n"], "flagged_at_mid_threshold": v["flagged"],
                 "mean_evidence_score": round(v["score_sum"] / v["n"], 4)}
             for k, v in sorted(per_type.items())}
    return {"thresholds": rows, "per_type": types,
            "seeds": len(list(seeds)) if not isinstance(seeds, range) else seeds.stop}
