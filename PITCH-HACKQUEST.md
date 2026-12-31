# WeightWatch — HackQuest final pitch (Developer Tools & Infrastructure)

## One-liner
Forensic weight-copying & collusion **evidence** for Bittensor subnet owners:
prove your validators actually validate.

## Problem
Weight-copying is a documented Bittensor free-rider problem: a lazy validator
copies the stake-weighted median of other validators' weights and earns
validator trust / dividends without evaluating miners. Commit-reveal blunts it
but does not remove it — we measured why: on 5 of 6 subnets we track, the
24-hour consensus cosine is ≥0.996, so a day-old copy loses almost nothing.
Subnet owners have had no evidence tool to act on: no history (RPCs prune it),
no similarity forensics, no false-positive discipline.

## What we built (solo, open source MIT, pure-stdlib analysis)
1. **Snapshot collector** — read-only Finney RPC, no wallet/fees: weight
   matrix, permits, trust, last_update, alpha stake, bonds, dividends, kappa,
   commit-reveal flag. Running since 22 Dec 2026 on SN44/64/4/1/8/19
   (42 snapshots in the first 2.5 days, then 6-hourly), building the archive
   the chain does not keep.
2. **Scanner CLI + static HTML report + JSON/CSV evidence packs** — pairwise
   cosine, Jaccard top-k, exact-duplicate groups, leave-one-out replication
   score vs the stake-weighted median, lag analysis (does today's vector fit
   yesterday's consensus better?), entropy/effective miners, stale-row
   detection. Framing is evidence + confidence, never a verdict.
3. **Yuma what-if simulator** — kappa × camouflage noise × stale consensus:
   what does a synthetic median-copier earn vs an equal-stake honest validator?
   A hyperparameter decision aid for owners.
4. **Synthetic validation** — injected median/lag/peer copiers + a collusion
   cluster into honest validators on a shared latent signal, 20 seeds.

## Measured results (live data)
- **SN4 & SN8 (commit-reveal on): 9-validator byte-identical groups**;
  SN4's group persisted the whole 42-snapshot window (9 validators always in
  it, only 2 unique vectors among 10). SN44: all 3 effective validators
  identical, vector never changed once. SN64's main 6-validator group is
  byte-identical first-to-last snapshot.
- **Lag**: consensus frozen ≥0.996 cosine/24h on 5/6 subnets → stale copying
  is nearly free there; SN1 is the control (consensus cosine 0.871/24h,
  median lag advantage −0.137 — copying is punished where evaluation is live).
  WeightWatch measures which regime a subnet is in.
- **Validation**: F1 **0.895**, precision **0.953** at the operating threshold;
  median-copier 20/20, collusion 60/60, honest false flags 5/280.
- **Yuma what-if on live snapshots**: copier dividend advantage 1.00–1.13× —
  small precisely because almost everyone is already at consensus; the mirror
  image is the cost of honest deviation.

## Why it wins Developer Impact / Reliability / Usability / Documentation
- **Impact**: 128+ subnet owners need validator-quality evidence for
  hyperparameter tuning, validator selection, and governance. One-off audits
  first, alerting subscriptions next; honest validators reuse the report as
  proof of independence to delegators.
- **Reliability**: pure-stdlib deterministic core, 10/10 unit tests, collector
  dedupes by block, locks against overlap, exits cleanly offline, never bursts.
  Precision-first thresholds with a live false-positive example documented.
- **Usability**: one command → self-contained HTML report + evidence pack;
  no wallet, no API key, no dependencies for analysis.
- **Documentation**: README with method, measured tables, limitations stated
  in the open (simplified Yuma model, peer-copy ambiguity, shared-software
  confound).

## Links
- Repo: github.com/CheynaX/weightwatch (MIT)
- Example reports: `examples/` (6 subnets + lag report)
- Demo video: [add link at submit]

Author: BosBa0 (GitHub CheynaX), solo entry.
