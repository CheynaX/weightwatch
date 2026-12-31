#!/usr/bin/env python3
"""WeightWatch collector ringan — snapshot weight matrix validator per jam.

Read-only, gratis, tanpa wallet. Koneksi LANGSUNG ke Finney (bukan proxy:
spike 20 Des 2026 membuktikan proxy 598 dtk vs langsung 2,2 dtk).
Hormati egress-gate: egress mati = catat ke collector.log + state, keluar
bersih (exit 0), TANPA retry/burst. Cron berikutnya yang mencoba lagi.

Pakai: nice -n 10 venv/bin/python collector.py [netuid ...]
Default subnet: 44 64 4 1 8 19
Output: snapshots/snapshot-<UTC>-block<N>.json.gz + snapshots/index.jsonl
State: collector-state.json (last_success, consecutive_failures)
"""
import fcntl
import gzip
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

# Jalur langsung: buang env proxy agar wss tidak lewat Cloak.
for _k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(_k, None)

BASE = Path(__file__).resolve().parent
SNAP_DIR = BASE / "snapshots"
LOG = BASE / "collector.log"
STATE = BASE / "collector-state.json"
URL = "wss://entrypoint-finney.opentensor.ai:443"
DEFAULT_NETUIDS = [44, 64, 4, 1, 8, 19]


def now_wib():
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("Asia/Jakarta")).strftime("%Y-%m-%d %H:%M:%S WIB")


def log(msg):
    line = f"[{now_wib()}] {msg}"
    print(line, flush=True)
    with LOG.open("a") as f:
        f.write(line + "\n")


def load_state():
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {"consecutive_failures": 0, "last_success_wib": None,
                "last_block": None, "total_snapshots": 0, "first_success_reported": False}


def save_state(st):
    STATE.write_text(json.dumps(st, indent=1))


def fail(st, reason):
    st["consecutive_failures"] = st.get("consecutive_failures", 0) + 1
    st["last_failure_wib"] = now_wib()
    st["last_failure_reason"] = reason
    save_state(st)
    log(f"SKIP/GAGAL ({st['consecutive_failures']}x beruntun): {reason} — keluar bersih, tanpa retry")
    return 0


def qmap(si, fn, netuid):
    return {int(k.value): v.value for k, v in
            si.query_map(module="SubtensorModule", storage_function=fn, params=[netuid])}


def qvec(si, fn, netuid):
    v = si.query(module="SubtensorModule", storage_function=fn, params=[netuid]).value
    return {i: x for i, x in enumerate(v or [])}


def qsingle(si, fn, netuid):
    return si.query(module="SubtensorModule", storage_function=fn, params=[netuid]).value


def subnet_summary(validators):
    """Cosine + exact-duplicate antar validator berpermit berbobot efektif."""
    vecs = {v["uid"]: {int(m): w / 65535.0 for m, w in v["weights"]}
            for v in validators if v["permit"] and v["weights"]}
    hashes = Counter(hashlib.sha256(
        json.dumps(sorted(v["weights"])).encode()).hexdigest()[:12]
        for v in validators if v["permit"] and v["weights"])
    dup_groups = sorted([c for c in hashes.values() if c > 1], reverse=True)
    sims = []
    uids = sorted(vecs)
    for i in range(len(uids)):
        for j in range(i + 1, len(uids)):
            a, b = vecs[uids[i]], vecs[uids[j]]
            dot = sum(a[m] * b[m] for m in a.keys() & b.keys())
            na = math.sqrt(sum(x * x for x in a.values()))
            nb = math.sqrt(sum(x * x for x in b.values()))
            if na and nb:
                sims.append(dot / (na * nb))
    sims.sort()
    return {
        "permit_effective": len(vecs),
        "unique_vectors": len(hashes),
        "exact_dup_groups": dup_groups,
        "validators_in_dup_groups": sum(dup_groups),
        "cosine_pairs": len(sims),
        "cosine_min": round(sims[0], 4) if sims else None,
        "cosine_median": round(sims[len(sims) // 2], 4) if sims else None,
        "cosine_max": round(sims[-1], 4) if sims else None,
        "pairs_ge_0999": sum(1 for s in sims if s >= 0.999),
    }


def main(netuids):
    SNAP_DIR.mkdir(exist_ok=True)
    lock_f = (BASE / ".collector.lock").open("w")
    try:
        fcntl.flock(lock_f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("SKIP: collector lain masih jalan (lock) — keluar bersih")
        return 0

    st = load_state()
    gate_path = Path.home() / "workspace/cloak/egress-gate.sh"
    gate = subprocess.run(["bash", str(gate_path)], capture_output=True,
                          text=True, timeout=60) if gate_path.exists() else None
    if gate is not None and gate.returncode != 0:
        return fail(st, f"egress-gate exit {gate.returncode}: {(gate.stdout + gate.stderr).strip()[:200]}")

    try:
        from substrateinterface import SubstrateInterface
    except ModuleNotFoundError:
        from substrate_interface import SubstrateInterface

    t0 = time.time()
    try:
        si = SubstrateInterface(url=URL, ss58_format=42)
        block = si.get_block_number(si.get_chain_head())
    except Exception as e:
        return fail(st, f"koneksi Finney gagal: {type(e).__name__}: {e}"[:300])
    log(f"connected {time.time()-t0:.1f}s chain={si.chain} block={block}")

    if st.get("last_block") == block:
        log(f"SKIP dedupe: block {block} sama dengan snapshot terakhir")
        return 0

    snapshot = {"url": URL, "fetched_at_unix": int(time.time()),
                "fetched_at_wib": now_wib(), "block": block, "subnets": {}}
    summaries = {}
    try:
        for netuid in netuids:
            t = time.time()
            weights = qmap(si, "Weights", netuid)
            trust = qvec(si, "ValidatorTrust", netuid)
            lastupd = qvec(si, "LastUpdate", netuid)
            permit = qvec(si, "ValidatorPermit", netuid)
            keys = qmap(si, "Keys", netuid)
            # v2 (23 Des): stake/bonds/dividends utk replication score + Yuma sim.
            # TotalHotkeyAlpha(hotkey, netuid) & Bonds DMAP diverifikasi live 23 Des.
            dividends = qvec(si, "Dividends", netuid)
            emission = qvec(si, "Emission", netuid)
            consensus = qvec(si, "Consensus", netuid)
            incentive = qvec(si, "Incentive", netuid)
            try:
                bonds = qmap(si, "Bonds", netuid)
            except Exception:
                bonds = {}
            validators, zero_rows = [], []
            for uid, w in sorted(weights.items()):
                eff = [[int(m), int(val)] for m, val in (w or []) if val]
                if w and not eff:
                    zero_rows.append(uid)  # baris nol/stale (temuan SN44 spike)
                if eff or permit.get(uid):
                    hk = keys.get(uid)
                    alpha_stake = None
                    if permit.get(uid) and hk:
                        try:
                            alpha_stake = si.query(
                                module="SubtensorModule",
                                storage_function="TotalHotkeyAlpha",
                                params=[hk, netuid]).value
                        except Exception:
                            alpha_stake = None
                    validators.append({
                        "uid": uid, "hotkey": hk,
                        "permit": bool(permit.get(uid)),
                        "validator_trust": trust.get(uid),
                        "last_update": lastupd.get(uid),
                        "alpha_stake": alpha_stake,
                        "dividends": dividends.get(uid),
                        "emission": emission.get(uid),
                        "consensus": consensus.get(uid),
                        "incentive": incentive.get(uid),
                        "bonds": [[int(m), int(val)] for m, val in (bonds.get(uid) or []) if val]
                                 if permit.get(uid) else [],
                        "weights": eff,
                    })
            sub = {
                "commit_reveal_enabled": qsingle(si, "CommitRevealWeightsEnabled", netuid),
                "kappa": qsingle(si, "Kappa", netuid),
                "tempo": qsingle(si, "Tempo", netuid),
                "subnetwork_n": qsingle(si, "SubnetworkN", netuid),
                "uids_total": len(keys),
                "permits": sum(1 for v in permit.values() if v),
                "zero_weight_rows": zero_rows,
                "validators": validators,
            }
            sub["summary"] = subnet_summary(validators)
            summaries[str(netuid)] = sub["summary"]
            snapshot["subnets"][str(netuid)] = sub
            s = sub["summary"]
            log(f"SN{netuid}: permit={sub['permits']} efektif={s['permit_effective']} "
                f"unik={s['unique_vectors']} dup_groups={s['exact_dup_groups']} "
                f"cosine_pairs={s['cosine_pairs']} median={s['cosine_median']} "
                f">=0.999={s['pairs_ge_0999']} zero_rows={zero_rows} {time.time()-t:.1f}s")
    except Exception as e:
        return fail(st, f"query storage gagal: {type(e).__name__}: {e}"[:300])

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = SNAP_DIR / f"snapshot-{stamp}-block{block}.json.gz"
    with gzip.open(path, "wt") as f:
        json.dump(snapshot, f, separators=(",", ":"))
    size = path.stat().st_size
    with (SNAP_DIR / "index.jsonl").open("a") as f:
        f.write(json.dumps({"file": path.name, "block": block, "bytes": size,
                            "fetched_at_wib": snapshot["fetched_at_wib"],
                            "summaries": summaries}) + "\n")
    st.update({"consecutive_failures": 0, "last_success_wib": now_wib(),
               "last_block": block, "last_file": path.name, "last_bytes": size,
               "total_snapshots": st.get("total_snapshots", 0) + 1})
    save_state(st)
    log(f"OK snapshot {path.name} {size} bytes, total {time.time()-t0:.1f}s, "
        f"snapshot ke-{st['total_snapshots']}")
    return 0


if __name__ == "__main__":
    sys.exit(main([int(x) for x in sys.argv[1:]] or DEFAULT_NETUIDS))
