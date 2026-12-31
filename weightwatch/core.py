"""WeightWatch core analysis — pure stdlib, no network, fully unit-tested.

Framing (deliberate): every output is *similarity evidence + confidence*,
never a verdict of copying. Shared validator software and genuinely stable
miner scores also produce similar weights; the report says so explicitly.

Vectors are sparse dicts {miner_uid: weight_float}. On-chain u16 weights are
normalised by 65535 at load time (see load_snapshot).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

U16 = 65535.0


# ---------------------------------------------------------------- vectors
def to_vec(weights):
    """[[miner_uid, u16], ...] -> {miner_uid: float} dropping zeros."""
    return {int(m): v / U16 for m, v in weights if v}


def cosine(a, b):
    if not a or not b:
        return 0.0
    dot = sum(a[m] * b[m] for m in a.keys() & b.keys())
    na = math.sqrt(sum(x * x for x in a.values()))
    nb = math.sqrt(sum(x * x for x in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def jaccard_topk(a, b, k=10):
    """Overlap of the k highest-weighted miners (support similarity)."""
    ta = {m for m, _ in sorted(a.items(), key=lambda kv: -kv[1])[:k]}
    tb = {m for m, _ in sorted(b.items(), key=lambda kv: -kv[1])[:k]}
    return len(ta & tb) / len(ta | tb) if ta | tb else 0.0


def entropy(vec):
    """Shannon entropy (bits) + effective miner count 2**H of normalised vec."""
    total = sum(vec.values())
    if total <= 0:
        return 0.0, 0.0
    h = -sum((v / total) * math.log2(v / total) for v in vec.values() if v > 0)
    return h, 2 ** h


def vector_hash(weights):
    return hashlib.sha256(json.dumps(sorted(weights)).encode()).hexdigest()[:12]


# ---------------------------------------------------------------- consensus
def stake_weighted_median(vecs, stakes):
    """Per-miner stake-weighted median across validators (Yuma-style target).

    vecs: {validator_uid: vec}; stakes: {validator_uid: float}.
    Validators missing a miner contribute weight 0 for that miner — exactly
    what a median-copying validator would replicate.
    """
    miners = set()
    for v in vecs.values():
        miners |= v.keys()
    total_stake = sum(stakes.get(u, 0.0) for u in vecs) or 1.0
    out = {}
    for m in miners:
        pairs = sorted((vecs[u].get(m, 0.0), stakes.get(u, 0.0)) for u in vecs)
        acc = 0.0
        for val, st in pairs:
            acc += st
            if acc >= total_stake / 2:
                out[m] = val
                break
    return {m: v for m, v in out.items() if v > 0}


def replication_scores(vecs, stakes):
    """Cosine of each validator to the stake-weighted median of the *others*.

    Leave-one-out matters: including yourself pulls the median toward you and
    flatters large validators. Returns {uid: score}.
    """
    scores = {}
    for uid in vecs:
        others = {u: v for u, v in vecs.items() if u != uid}
        if not others:
            scores[uid] = 0.0
            continue
        med = stake_weighted_median(others, stakes)
        scores[uid] = cosine(vecs[uid], med)
    return scores


# ---------------------------------------------------------------- clusters
def exact_duplicate_groups(validators):
    """Groups (>=2) of permit validators with byte-identical u16 weight rows."""
    by_hash = defaultdict(list)
    for v in validators:
        if v.get("permit") and v.get("weights"):
            by_hash[vector_hash(v["weights"])].append(v["uid"])
    return sorted((sorted(g) for g in by_hash.values() if len(g) > 1),
                  key=len, reverse=True)


def similarity_clusters(vecs, threshold=0.999):
    """Connected components under cosine >= threshold (union-find)."""
    parent = {u: u for u in vecs}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    uids = sorted(vecs)
    for i, a in enumerate(uids):
        for b in uids[i + 1:]:
            if cosine(vecs[a], vecs[b]) >= threshold:
                parent[find(a)] = find(b)
    groups = defaultdict(list)
    for u in uids:
        groups[find(u)].append(u)
    return sorted((sorted(g) for g in groups.values() if len(g) > 1),
                  key=len, reverse=True)


# ---------------------------------------------------------------- evidence
def evidence_score(max_cosine, dup_group_size, replication, lag_advantage=0.0):
    """0..1 similarity-evidence score. Weights documented in README.

    max_cosine: nearest neighbour cosine; dup_group_size: exact-duplicate
    group size (1 = unique); replication: leave-one-out median cosine;
    lag_advantage: cos(t, consensus t-1) - cos(t, consensus t), clipped.
    """
    # Soft-threshold cosine/replication at 0.90: honest validators on a
    # shared quality signal already reach ~0.85-0.93, so raw values saturate
    # and cannot separate copiers (measured in synthetic.py). Only similarity
    # *above* the honest band earns evidence.
    def excess(x):
        return min(max((x - 0.90) / 0.10, 0.0), 1.0)
    dup = min(max(dup_group_size - 1, 0), 8) / 8
    lag = min(max(lag_advantage, 0.0), 0.05) / 0.05
    return round(0.35 * excess(max_cosine) + 0.25 * dup
                 + 0.30 * excess(replication) + 0.10 * lag, 4)


def analyse_subnet(subnet, block=None):
    """Full per-validator evidence table for one subnet snapshot dict."""
    vals = [v for v in subnet["validators"] if v.get("permit") and v.get("weights")]
    vecs = {v["uid"]: to_vec(v["weights"]) for v in vals}
    stakes = {v["uid"]: float(v.get("alpha_stake") or 0) for v in vals}
    stake_known = any(stakes.values())
    if not stake_known:  # pre-v2 snapshots: equal stakes, flagged in output
        stakes = {u: 1.0 for u in vecs}
    repl = replication_scores(vecs, stakes)
    dup_of = {}
    for g in exact_duplicate_groups(subnet["validators"]):
        for u in g:
            dup_of[u] = len(g)
    rows = []
    for v in vals:
        uid = v["uid"]
        sims = sorted(((cosine(vecs[uid], vecs[o]), o) for o in vecs if o != uid),
                      reverse=True)
        h, eff = entropy(vecs[uid])
        rows.append({
            "uid": uid, "hotkey": v.get("hotkey"),
            "nnz": len(vecs[uid]),
            "entropy_bits": round(h, 3), "effective_miners": round(eff, 2),
            "max_cosine": round(sims[0][0], 6) if sims else 0.0,
            "nearest_uid": sims[0][1] if sims else None,
            "mean_cosine": round(sum(s for s, _ in sims) / len(sims), 6) if sims else 0.0,
            "jaccard_top10_nearest": round(
                jaccard_topk(vecs[uid], vecs[sims[0][1]]), 4) if sims else 0.0,
            "exact_dup_group_size": dup_of.get(uid, 1),
            "replication_score": round(repl[uid], 6),
            "validator_trust": v.get("validator_trust"),
            "dividends": v.get("dividends"),
            "alpha_stake": v.get("alpha_stake"),
            "last_update": v.get("last_update"),
            "last_update_age_blocks": (block - v["last_update"])
                if block and v.get("last_update") else None,
            "evidence_score": evidence_score(
                sims[0][0] if sims else 0.0, dup_of.get(uid, 1), repl[uid]),
        })
    rows.sort(key=lambda r: -r["evidence_score"])
    pair_sims = [cosine(vecs[a], vecs[b]) for i, a in enumerate(sorted(vecs))
                 for b in sorted(vecs)[i + 1:]]
    pair_sims.sort()
    return {
        "stake_weighted": stake_known,
        "permit_effective": len(vals),
        "unique_vectors": len({vector_hash(v["weights"]) for v in vals}),
        "exact_duplicate_groups": exact_duplicate_groups(subnet["validators"]),
        "similarity_clusters_0999": similarity_clusters(vecs),
        "cosine_pairs": len(pair_sims),
        "cosine_median": round(pair_sims[len(pair_sims) // 2], 6) if pair_sims else None,
        "pairs_ge_0999": sum(1 for s in pair_sims if s >= 0.999),
        "validators": rows,
    }


# ---------------------------------------------------------------- lag
def lag_analysis(snapshots, netuid, lag_steps=1):
    """Lagged-similarity over a snapshot series (oldest -> newest).

    For each validator present at t and t-1: lag_advantage =
    cos(vec_t, consensus_{t-1}) - cos(vec_t, consensus_t), consensus =
    stake-weighted median (equal stakes when stake unknown). A persistent
    positive advantage is the fingerprint of copying yesterday's consensus;
    honest validators move *with* the consensus. Also reports how often a
    validator's vector at t exactly equals another's vector at t-1.
    """
    series = []
    for snap in snapshots:
        sub = snap["subnets"].get(str(netuid))
        if not sub:
            continue
        vals = [v for v in sub["validators"] if v.get("permit") and v.get("weights")]
        vecs = {v["uid"]: to_vec(v["weights"]) for v in vals}
        stakes = {v["uid"]: float(v.get("alpha_stake") or 0) for v in vals}
        if not any(stakes.values()):
            stakes = {u: 1.0 for u in vecs}
        hashes = {v["uid"]: vector_hash(v["weights"]) for v in vals}
        series.append((snap.get("block"), vecs, stakes, hashes))
    per_uid = defaultdict(list)
    exact_lag_hits = Counter()
    for (b0, v0, s0, h0), (b1, v1, s1, h1) in zip(series, series[lag_steps:]):
        if not v0 or not v1:
            continue
        cons_prev = stake_weighted_median(v0, s0)
        cons_now = stake_weighted_median(v1, s1)
        prev_hashes = set(h0.values())
        for uid, vec in v1.items():
            if uid not in v0:
                continue
            per_uid[uid].append(cosine(vec, cons_prev) - cosine(vec, cons_now))
            if h1[uid] in prev_hashes and h1[uid] != h0.get(uid):
                exact_lag_hits[uid] += 1
    out = []
    for uid, advs in per_uid.items():
        out.append({
            "uid": uid, "transitions": len(advs),
            "mean_lag_advantage": round(sum(advs) / len(advs), 6),
            "positive_fraction": round(sum(1 for a in advs if a > 0.001) / len(advs), 3),
            "exact_lag_copy_hits": exact_lag_hits.get(uid, 0),
        })
    out.sort(key=lambda r: -r["mean_lag_advantage"])
    return {"netuid": netuid, "snapshots_used": len(series), "lag_steps": lag_steps, "validators": out}


# ---------------------------------------------------------------- loading
def load_snapshot(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def load_snapshot_dir(directory):
    paths = sorted(Path(directory).glob("snapshot-*.json.gz"))
    return [load_snapshot(p) for p in paths]
