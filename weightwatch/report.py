"""Static HTML report generator — no build step, no external assets.

One self-contained file a subnet owner can open, attach to a governance post,
or publish on GitHub Pages. Inline SVG cluster graph + evidence table.
Language is evidence + confidence, never a verdict (see core.py).
"""
from __future__ import annotations

import html
import math


def _cluster_svg(vecs_uids, clusters, size=420):
    pos = {}
    n = max(len(vecs_uids), 1)
    for i, uid in enumerate(vecs_uids):
        ang = 2 * math.pi * i / n
        pos[uid] = (size / 2 + (size / 2 - 40) * math.cos(ang),
                    size / 2 + (size / 2 - 40) * math.sin(ang))
    in_cluster = {u for g in clusters for u in g}
    parts = [f'<svg width="{size}" height="{size}" role="img" '
             f'aria-label="validator similarity clusters">']
    for g in clusters:
        for a in g:
            for b in g:
                if a < b:
                    x1, y1 = pos[a]
                    x2, y2 = pos[b]
                    parts.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" '
                                 f'y2="{y2:.0f}" stroke="#c0392b" stroke-opacity="0.35"/>')
    for uid, (x, y) in pos.items():
        colour = "#c0392b" if uid in in_cluster else "#2471a3"
        parts.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="13" fill="{colour}"/>'
                     f'<text x="{x:.0f}" y="{y + 4:.0f}" text-anchor="middle" '
                     f'font-size="10" fill="#fff">{uid}</text>')
    parts.append("</svg>")
    return "".join(parts)


def render_report(netuid, analysis, meta=None, lag=None, yuma_rows=None):
    meta = meta or {}
    rows = []
    for r in analysis["validators"]:
        rows.append(
            "<tr><td>{uid}</td><td>{evidence_score:.3f}</td><td>{max_cosine:.4f}</td>"
            "<td>{nearest_uid}</td><td>{exact_dup_group_size}</td>"
            "<td>{replication_score:.4f}</td><td>{effective_miners}</td>"
            "<td>{validator_trust}</td><td>{last_update_age_blocks}</td></tr>".format(
                **{k: html.escape(str(v)) if isinstance(v, str) else v
                   for k, v in r.items()}))
    lag_html = ""
    if lag and lag["validators"]:
        lag_rows = "".join(
            f"<tr><td>{r['uid']}</td><td>{r['mean_lag_advantage']:+.5f}</td>"
            f"<td>{r['positive_fraction']:.0%}</td><td>{r['exact_lag_copy_hits']}</td>"
            f"<td>{r['transitions']}</td></tr>" for r in lag["validators"][:15])
        lag_html = (f"<h2>Lag analysis ({lag['snapshots_used']} snapshots)</h2>"
                    "<p>Positive lag advantage = today's weights match <em>yesterday's</em> "
                    "consensus better than today's — the fingerprint of copying with a "
                    "one-tempo delay. Honest validators move with the consensus.</p>"
                    "<table><tr><th>UID</th><th>Mean lag advantage</th><th>Positive</th>"
                    f"<th>Exact lag-copy hits</th><th>Transitions</th></tr>{lag_rows}</table>")
    yuma_html = ""
    if yuma_rows:
        y_rows = "".join(
            f"<tr><td>{r['kappa']}</td><td>{'lagged' if r['lagged'] else 'fresh'}</td>"
            f"<td>{r['noise']:.0%}</td><td>{r['advantage_ratio']}</td></tr>"
            for r in yuma_rows)
        yuma_html = ("<h2>Yuma what-if: does copying pay?</h2>"
                     "<p>Simulated dividend advantage of a synthetic median-copier vs an "
                     "equal-stake honest validator (simplified clipping model — see README). "
                     "Ratio &gt; 1 means copying pays under these parameters.</p>"
                     "<table><tr><th>kappa</th><th>Copied consensus</th><th>Camouflage noise</th>"
                     f"<th>Advantage ratio</th></tr>{y_rows}</table>")
    uids = [r["uid"] for r in analysis["validators"]]
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>WeightWatch — SN{netuid} validator weight evidence</title>
<style>body{{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#1a1a1a}}
table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{border:1px solid #ddd;padding:4px 8px;text-align:right}}
th{{background:#f4f6f7}}.warn{{background:#fdf2e9;border-left:4px solid #e67e22;padding:.6rem 1rem}}</style></head>
<body><h1>WeightWatch — SN{netuid}</h1>
<p><em>Prove your validators actually validate.</em> Block {meta.get('block','?')} ·
{meta.get('fetched_at_wib','')} · commit-reveal {'on' if meta.get('commit_reveal_enabled') else 'off'} ·
tempo {meta.get('tempo','?')} · stake-weighted: {analysis['stake_weighted']}</p>
<p>{analysis['permit_effective']} permit validators with effective weights ·
{analysis['unique_vectors']} unique weight vectors ·
exact-duplicate groups {analysis['exact_duplicate_groups']} ·
cosine median {analysis['cosine_median']} ({analysis['pairs_ge_0999']}/{analysis['cosine_pairs']} pairs ≥ 0.999)</p>
<div class="warn"><strong>How to read this:</strong> similarity is evidence, not a verdict.
Shared validator software and genuinely stable miner scores also produce similar weights.
Use the evidence score to decide where to look closer — then talk to the validator.</div>
<h2>Similarity clusters (cosine ≥ 0.999)</h2>
{_cluster_svg(uids, analysis['similarity_clusters_0999'])}
<h2>Per-validator evidence</h2>
<table><tr><th>UID</th><th>Evidence</th><th>Max cosine</th><th>Nearest</th><th>Exact-dup group</th>
<th>Replication</th><th>Eff. miners</th><th>VTrust</th><th>Last-update age (blocks)</th></tr>
{''.join(rows)}</table>
{lag_html}{yuma_html}
<p><small>Generated by WeightWatch (open source, MIT). Data: Finney RPC read-only snapshots.
Evidence score = 0.35·excess(max-cosine) + 0.25·exact-dup + 0.30·excess(replication) + 0.10·lag, excess = similarity above the 0.90 honest band.</small></p>
</body></html>"""
