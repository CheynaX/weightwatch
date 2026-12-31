"""WeightWatch CLI (argparse, stdlib only).

  weightwatch scan   --snapshots DIR --netuid 64 [--out report.html] [--json ev.json]
  weightwatch lag    --snapshots DIR --netuid 64
  weightwatch yuma   --snapshots DIR --netuid 64
  weightwatch validate            # synthetic precision/recall
Live collection is collector.py (hourly cron); analysis never needs network.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from . import core, synthetic, yuma
from .report import render_report


def _latest(snapshots, netuid):
    for snap in reversed(snapshots):
        if str(netuid) in snap["subnets"]:
            return snap
    raise SystemExit(f"no snapshot contains SN{netuid}")


def _vecs_stakes(subnet):
    vals = [v for v in subnet["validators"] if v.get("permit") and v.get("weights")]
    vecs = {v["uid"]: core.to_vec(v["weights"]) for v in vals}
    stakes = {v["uid"]: float(v.get("alpha_stake") or 0) for v in vals}
    if not any(stakes.values()):
        stakes = {u: 1.0 for u in vecs}
    return vecs, stakes


def cmd_scan(args):
    snaps = core.load_snapshot_dir(args.snapshots)
    snap = _latest(snaps, args.netuid)
    subnet = snap["subnets"][str(args.netuid)]
    analysis = core.analyse_subnet(subnet, block=snap.get("block"))
    lag = core.lag_analysis(snaps, args.netuid)
    vecs, stakes = _vecs_stakes(subnet)
    lag_cons = None
    if len(snaps) >= 2:
        prev = _latest(snaps[:-1], args.netuid)["subnets"][str(args.netuid)]
        pv, ps = _vecs_stakes(prev)
        lag_cons = core.stake_weighted_median(pv, ps)
    yuma_rows = yuma.sweep(vecs, stakes, lag_consensus=lag_cons)
    meta = {"block": snap.get("block"), "fetched_at_wib": snap.get("fetched_at_wib"),
            "commit_reveal_enabled": subnet.get("commit_reveal_enabled"),
            "tempo": subnet.get("tempo")}
    print(f"SN{args.netuid} block {meta['block']} permit_effective="
          f"{analysis['permit_effective']} unique={analysis['unique_vectors']} "
          f"dup_groups={analysis['exact_duplicate_groups']} "
          f"cosine_median={analysis['cosine_median']}")
    for r in analysis["validators"][:10]:
        print(f"  uid{r['uid']:<4} evidence={r['evidence_score']:.3f} "
              f"max_cos={r['max_cosine']:.4f} dup={r['exact_dup_group_size']} "
              f"repl={r['replication_score']:.4f} eff_miners={r['effective_miners']}")
    if args.out:
        Path(args.out).write_text(render_report(args.netuid, analysis, meta, lag, yuma_rows))
        print(f"report -> {args.out}")
    if args.json:
        Path(args.json).write_text(json.dumps(
            {"netuid": args.netuid, "meta": meta, "analysis": analysis,
             "lag": lag, "yuma": yuma_rows}, indent=1))
        print(f"evidence json -> {args.json}")
    if args.csv:
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=list(analysis["validators"][0].keys()))
        w.writeheader()
        w.writerows(analysis["validators"])
        Path(args.csv).write_text(buf.getvalue())
        print(f"evidence csv -> {args.csv}")
    return 0


def cmd_lag(args):
    snaps = core.load_snapshot_dir(args.snapshots)
    lag = core.lag_analysis(snaps, args.netuid, lag_steps=args.lag_steps)
    print(json.dumps(lag, indent=1))
    return 0


def cmd_yuma(args):
    snaps = core.load_snapshot_dir(args.snapshots)
    snap = _latest(snaps, args.netuid)
    vecs, stakes = _vecs_stakes(snap["subnets"][str(args.netuid)])
    lag_cons = None
    if len(snaps) >= 2:
        prev = _latest(snaps[:-1], args.netuid)["subnets"][str(args.netuid)]
        pv, ps = _vecs_stakes(prev)
        lag_cons = core.stake_weighted_median(pv, ps)
    for r in yuma.sweep(vecs, stakes, lag_consensus=lag_cons):
        print(f"kappa={r['kappa']} {'lagged' if r['lagged'] else 'fresh '} "
              f"noise={r['noise']:.0%} advantage={r['advantage_ratio']} "
              f"copier_share={r['copier_dividend_share']}")
    return 0


def cmd_validate(args):
    result = synthetic.evaluate(seeds=range(args.seeds))
    print(json.dumps(result, indent=1))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="weightwatch", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("scan", cmd_scan), ("lag", cmd_lag), ("yuma", cmd_yuma)):
        sp = sub.add_parser(name)
        sp.add_argument("--snapshots", required=True, help="snapshot directory")
        sp.add_argument("--netuid", type=int, required=True)
        if name == "lag":
            sp.add_argument("--lag-steps", type=int, default=1,
                            help="snapshots back to compare (24 = ~1 day hourly)")
        if name == "scan":
            sp.add_argument("--out", help="static HTML report path")
            sp.add_argument("--json", help="evidence pack JSON path")
            sp.add_argument("--csv", help="evidence pack CSV path")
        sp.set_defaults(fn=fn)
    sp = sub.add_parser("validate")
    sp.add_argument("--seeds", type=int, default=20)
    sp.set_defaults(fn=cmd_validate)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
