# WeightWatch demo video script (2–3 minutes)

Format: screen recording, terminal + HTML report, voiceover (English).
Total spoken ≈ 340 words ≈ 2:30 at calm pace. Record at 1080p, terminal font ≥16pt.

---

**[0:00–0:20] Hook — the finding first**
*Screen: examples/report-sn4.html, cluster graph with the 9-validator group highlighted.*
> "On subnet 4, nine of ten permit validators submit byte-identical weight
> rows. Commit-reveal is on. It has been the same group for three days.
> Maybe they share software. Maybe nobody is evaluating miners. Until now,
> the subnet owner had no way to even see this. This is WeightWatch."

**[0:20–0:50] Problem**
*Screen: README top / tagline.*
> "Weight-copying is Bittensor's documented free-rider problem: copy the
> stake-weighted median, earn trust and dividends, skip the evaluation.
> Commit-reveal blunts it, but when consensus barely moves — and we measured
> it: 24-hour consensus cosine above 0.996 on five of six subnets — a stale
> copy loses almost nothing."

**[0:50–1:30] Live scan**
*Screen: terminal.*
```
python3 -m weightwatch scan --snapshots snapshots --netuid 8 \
    --out report-sn8.html --json evidence-sn8.json --csv evidence-sn8.csv
```
*Open report-sn8.html, scroll evidence table.*
> "One command, read-only Finney RPC, no wallet, no fees. Pairwise cosine,
> exact-duplicate groups, replication score against the leave-one-out
> stake-weighted median, entropy, last-update age. Every validator gets an
> evidence score — evidence, not a verdict. The report says so, in the report,
> because shared software and stable miners also look similar."

**[1:30–1:55] History + lag**
*Screen: examples/lag-report.md table.*
> "Our collector has snapshotted six subnets since December 22nd — history
> RPCs prune away. Lag analysis shows which regime your subnet is in: SN1's
> consensus moves, stale copies get punished, median lag advantage minus
> 0.14. On frozen subnets, duplicate-group persistence is the signal —
> SN64's main group is byte-identical across the whole window."

**[1:55–2:20] Validation + simulator**
*Screen: terminal `python3 -m weightwatch validate`, then `yuma` sweep.*
> "We inject known copiers into honest validators: median-copier caught
> 20 of 20, collusion cluster 60 of 60, precision 0.953, F1 0.895.
> And the Yuma what-if simulator shows owners what a copier earns under
> different kappa — measured on live snapshots at 1.00 to 1.13 times an
> honest validator, small precisely because everyone is already at consensus."

**[2:20–2:40] Close**
*Screen: GitHub repo + report side by side.*
> "WeightWatch: prove your validators actually validate. Open source, MIT,
> pure-stdlib analysis, runs anywhere. Subnet owners get audit evidence;
> honest validators get proof of independence for their delegators."

---

Recording checklist:
- [ ] Fresh scan run recorded (not a stale screenshot); block number visible
- [ ] No wallet, keys, or personal tabs on screen
- [ ] Captions burned in or uploaded (judges may watch muted)
- [ ] Link in HackQuest project + README; thumbnail = SN4 cluster graph
