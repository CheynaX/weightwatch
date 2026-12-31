# WeightWatch lag & duplicate-stability report — 42 snapshots, 22–24 Dec 2026

Window: 22 Dec 06:37 WIB → 24 Dec 19:55 WIB (blocks 9,774,312 → 9,792,706),
42 collector snapshots of SN44/64/4/1/8/19. Lag pairing is time-based
(hourly cadence, then 6-hourly from 23 Dec): each snapshot paired with the
one closest to t−6h/12h/24h (±2h). Raw numbers: `lag-report.json`.

> **Evidence, not verdicts.** Similarity is evidence + confidence, never proof
> of copying. Shared validator software and genuinely stable miner scores also
> produce similar weights.

## Exact-duplicate groups are stable, not one-block accidents

| Subnet | Largest dup group (min/med/max) | Validators in dup groups (median) | Unique vectors (median) | Always in a dup group (42/42) |
|---|---|---|---|---|
| SN44 | 3 / 3 / 3 | 3 | 1 | uid 65, 124, 184 (all of them; vector never changed once) |
| SN64 | 3 / 6 / 10 | 9 | 6 | uid 6, 61, 158, 220, 252 |
| SN4 (commit-reveal on) | 7 / 9 / 9 | 9 | 2 | uid 6, 28, 31, 50, 57, 109, 146, 238, 247 |
| SN1 (commit-reveal on) | 1 / 2 / 3 | 4 | 7 | none |
| SN8 (commit-reveal on) | 4 / 7 / 9 | 8 | 7 | uid 27, 31, 114, 168 |
| SN19 | 6 / 7 / 7 | 7 | 3 | uid 61, 67, 103, 124, 202, 221, 241 |

SN64's main group (uid 6, 61, 158, 220, 234, 252) is byte-identical in the
first and last snapshot of the window. SN4 keeps a 9-validator identical group
under commit-reveal for the whole window. SN1 is the healthy contrast: largest
group ≤3, nobody always in a group, and 8 of 9 validators changed their vector
at every single snapshot (41 changes / 42 appearances) — the one exception,
uid 248, never changed at all.

## Lag analysis: consensus barely moves — that is the finding

Lag advantage = cos(vec_t, consensus_{t−lag}) − cos(vec_t, consensus_t).
Positive = today's vector fits the *old* consensus better (copying fingerprint).

| Subnet | Consensus movement cos, 24h (median) | Lag-24h advantage, median validator | Max validator | Validators with positive mean |
|---|---|---|---|---|
| SN44 | 1.000000 | 0.000000 | 0.000000 | 0 |
| SN64 | 0.996167 | −0.004658 | −0.004631 | 0 |
| SN4 | 0.999576 | −0.000357 | −0.000357 | 0 |
| SN1 | 0.871099 | −0.137112 | −0.002899 | 0 |
| SN8 | 1.000000 | −0.000018 | +0.000057 | 0 |
| SN19 | 0.997808 | −0.001935 | +0.001935 | 1 (uid 20) |

6h and 12h lags show the same pattern, smaller. Interpretation, honestly:

1. **On 5 of 6 subnets the consensus is nearly frozen over 24h** (cosine
   ≥0.996), so a stale copy loses almost nothing — lag advantage ≈ 0 for
   everyone, copier or not. This is exactly why weight-copying is profitable
   and why commit-reveal alone does not remove it: the copy does not need to
   be fresh. The forensic signal that *does* separate is exact-duplicate
   persistence (above), not lag, at this history length.
2. **SN1 is the control case**: its consensus actually moves (24h cosine
   0.871) and there lag advantage is strongly negative (median −0.137) —
   validators track the fresh consensus and a day-old copy would be punished.
   Where evaluation is live, copying stops paying. WeightWatch measures which
   regime a subnet is in; that measurement is the product.
3. **False-positive guard, live example**: SN19 uid 20 is the only validator
   with positive mean lag advantage (+0.0019 at 24h, positive in 84% of
   transitions, its vector matched a 24h-old vector in 19/19 pairs). But it
   changed its own vector only twice in 42 snapshots and sits in a duplicate
   group just 12% of the time — a mostly static vector that coincides with
   yesterday's consensus, not evidence of copying. The report flags it for a
   human to look at; it does not accuse. This is the precision-first design
   working as intended.

History keeps accumulating (collector runs 6-hourly); lag evidence over
7–28 days is where a one-tempo copier separates from a static honest row.
