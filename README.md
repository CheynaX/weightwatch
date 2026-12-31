# WeightWatch — Prove your validators actually validate

Forensic weight-copying & collusion **evidence** for Bittensor subnet owners.
Built for the Bittensor Global Hackathon (Developer Tools & Infrastructure track).

Weight-copying is a documented Bittensor problem: a lazy validator copies the
stake-weighted median of other validators' weights and earns validator trust /
dividends without evaluating miners. Commit-reveal blunts it but does not remove
it — when weights are stable, a stale copy is still accurate. Subnet owners have
had no evidence tool to act on. WeightWatch is that tool.

> **Evidence, not verdicts.** Similarity is evidence + confidence, never proof of
> copying. Shared validator software and genuinely stable miner scores also
> produce similar weights. Every report says this, in the report.

## What it does

1. **Snapshot collector** (`collector.py`) — hourly, read-only Finney RPC
   (`wss://entrypoint-finney.opentensor.ai:443`, no wallet, no fees): weight
   matrix, validator permits, trust, `last_update`, alpha stake
   (`TotalHotkeyAlpha`), bonds, dividends, kappa, commit-reveal flag.
   Builds the history archive RPCs prune away.
2. **Scanner CLI + static report** — `weightwatch scan --netuid 64` produces a
   self-contained HTML report (cluster graph, per-validator evidence table)
   plus JSON/CSV evidence packs:
   - pairwise cosine similarity + Jaccard top-k
   - exact-duplicate weight-vector groups (byte-identical u16 rows)
   - **replication score**: cosine to the leave-one-out stake-weighted median
   - **lag analysis**: does today's vector match *yesterday's* consensus better
     than today's? (the fingerprint of copying with a one-tempo delay;
     `--lag-steps 24` for daily lag on hourly snapshots)
   - entropy / effective miner count, `last_update` age, zero-row detection
3. **Yuma what-if simulator** — simplified clipping model: how much dividend
   advantage does a synthetic median-copier get vs an equal-stake honest
   validator, across kappa, camouflage noise, and stale (commit-reveal-lagged)
   consensus? A decision aid for tuning subnet hyperparameters.
4. **Synthetic validation** — injects known median/lag/peer copiers and a
   collusion cluster into honest validators scoring a shared latent quality
   signal with independent noise; reports precision/recall/F1.

## Measured results (live data, 23 Dec 2026, block 9,782,309)

Hourly snapshots of SN44/64/4/1/8/19 since 22 Dec 2026 (28 snapshots at first
analysis). Permit validators with effective weights:

| Subnet | Validators | Unique vectors | Largest exact-dup group | Cosine median |
|---|---|---|---|---|
| SN44 | 3 | 1 | 3 | 1.000 |
| SN64 | 13 | 9 | 3 | 1.000 |
| SN4 (commit-reveal on) | 10 | 2 | 9 | 1.000 |
| SN1 (commit-reveal on) | 9 | 6 | 2 | 1.000 |
| SN8 (commit-reveal on) | 13 | 5 | 9 | 1.000 |
| SN19 | 9 | 3 | 7 | 1.000 |

Homogeneity this extreme is the finding, whatever its cause: on SN4 and SN8,
9 of 10–13 permit validators submit byte-identical weight rows. Example
reports for all six subnets are in [`examples/`](examples/).

Lag analysis at 1-hour lag is near zero everywhere — consensus barely moves
hour to hour, which is itself why stale copying works. The collector keeps
running; daily-lag evidence strengthens as history grows.

### Lag & duplicate stability, 42 snapshots (22–24 Dec 2026)

Full report: [`examples/lag-report.md`](examples/lag-report.md) (+ raw
`examples/lag-report.json`). Headlines: exact-duplicate groups are stable,
not one-block accidents — SN4's 9-validator group persisted the whole window
under commit-reveal, SN44's 3 validators never changed vector once, SN64's
main 6-validator group is byte-identical first-to-last snapshot. Lag advantage
at 6/12/24h is ≈0 on 5 of 6 subnets because the consensus itself is frozen
(24h cosine ≥0.996) — a stale copy loses almost nothing, which is the
mechanism that makes copying pay. SN1 is the control: consensus cosine
0.871/24h, median lag advantage −0.137, copying punished where evaluation is
live. One live false-positive guard example (SN19 uid 20, static vector) is
documented in the report — flagged for a human, not accused.

Yuma what-if on live snapshots: a fresh median-copier's dividend advantage is
1.00–1.13× depending on subnet — small precisely because almost everyone is
already at consensus. The cost of deviating honestly is the mirror image.

## Synthetic validation (20 seeds, 14 honest + 6 injected copiers each)

| Evidence threshold | Precision | Recall | F1 |
|---|---|---|---|
| 0.30 | 0.815 | 0.992 | **0.895** |
| 0.45 | 0.953 | 0.842 | 0.894 |
| 0.60 | 1.000 | 0.667 | 0.800 |

Per type at threshold 0.45: median-copier 20/20 flagged, collusion 60/60,
lag-copier 16/20, peer-copier 5/20 (hardest — the copied validator and the
copier form an ambiguous pair; the report flags the pair, a human decides),
honest false flags 5/280.

Evidence score = 0.35·excess(max-cosine) + 0.25·exact-dup-group +
0.30·excess(replication) + 0.10·lag, where excess() only counts similarity
above 0.90 — honest validators on a shared signal already reach ~0.85–0.93,
so raw cosine cannot separate copiers (measured, hence the transform).

## Quick start

```bash
# analysis: pure stdlib, no dependencies, no network
python3 -m weightwatch validate                 # synthetic precision/recall
python3 -m weightwatch scan --snapshots snapshots --netuid 64 \
    --out report-sn64.html --json evidence-sn64.json --csv evidence-sn64.csv
python3 -m weightwatch lag  --snapshots snapshots --netuid 64 --lag-steps 24
python3 -m weightwatch yuma --snapshots snapshots --netuid 64

# collector: needs substrate-interface, read-only, no wallet
pip install "substrate-interface>=1.9"
python3 collector.py 44 64 4 1 8 19             # one snapshot; cron hourly

# tests
python3 -m unittest discover -s tests -v        # 10 tests
```

## Design notes & limitations

- **Reliability**: analysis core is pure stdlib with deterministic seeds;
  collector dedupes by block, locks against overlap, exits cleanly when the
  network is down, and never retries in a burst. Zero-weight stale rows
  (found live on SN44) are detected, not counted as signal.
- **Yuma model is simplified**: kappa-quantile consensus, clipping at
  consensus, dividend ∝ stake × Σ clipped weights. It is a decision aid,
  not a bit-exact subtensor replay; bonds/liquid-alpha dynamics are out of
  scope for v0.1 and stated as such.
- **False positives**: shared software, stable miners, and the peer-copy
  victim all look similar. Threshold 0.45 favours precision; owners should
  talk to flagged validators before acting.
- Stake weighting uses alpha stake per hotkey; pre-stake snapshots fall back
  to equal stakes and the report flags `stake_weighted: false`.

## Who pays (go-to-market)

128+ subnet owners need validator-quality evidence for hyperparameter tuning,
validator selection, and governance posts: one-off audit reports first, then
alerting subscriptions. Honest validators use the same report as proof of
independence to delegators. Incubators use it for due diligence on new subnets.

## License

MIT. Author: BosBa0 (GitHub CheynaX), solo entry, Bittensor Global Hackathon.
