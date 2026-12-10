"""Self-contained management dashboard exports (HTML and long-form CSV)."""

import csv
import html
from pathlib import Path


def _e(value):
    return html.escape(str(value if value is not None else ""))


def _svg_bar_chart(rows, label_key, value_key, *, width=760, height=250, title=""):
    if not rows:
        return '<p class="empty">No data available for this chart yet.</p>'
    left, right, top, bottom = 170, 30, 24, 34
    plot_width = width - left - right
    row_height = max(24, min(42, (height - top - bottom) / len(rows)))
    max_value = max(float(item.get(value_key) or 0) for item in rows) or 1
    actual_height = max(height, int(top + bottom + row_height * len(rows)))
    parts = [f'<svg role="img" aria-label="{_e(title)}" viewBox="0 0 {width} {actual_height}" class="chart">']
    for index, item in enumerate(rows):
        y = top + index * row_height
        value = float(item.get(value_key) or 0)
        bar_width = plot_width * value / max_value
        label = _e(item.get(label_key, ""))
        parts.append(f'<text x="{left-10}" y="{y+row_height*.68:.1f}" text-anchor="end" class="axis">{label}</text>')
        parts.append(f'<rect x="{left}" y="{y+4:.1f}" width="{bar_width:.1f}" height="{row_height-8:.1f}" rx="4" class="bar"><title>{label}: {value:g}</title></rect>')
        parts.append(f'<text x="{left+bar_width+7:.1f}" y="{y+row_height*.68:.1f}" class="value">{value:g}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _sequence_svg(rows, width=820, height=300):
    if not rows:
        return '<p class="empty">Sequence trends will appear after more validation runs are saved.</p>'
    runs = sorted({int(row["run"]) for row in rows})
    sequences = sorted({row["sequence"] for row in rows})
    left, right, top, bottom = 52, 24, 24, 42
    plot_w, plot_h = width-left-right, height-top-bottom
    max_y = max(int(row["count"]) for row in rows) or 1
    palette = ["#245b9e", "#16856b", "#b06a16", "#8b5db2", "#b34d55", "#4b788e"]
    output = [f'<svg role="img" aria-label="Finding count by sequence across saved validation runs" viewBox="0 0 {width} {height}" class="chart">']
    for tick in range(5):
        y = top + plot_h * tick / 4
        value = max_y * (4-tick) / 4
        output.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" class="gridline"/>')
        output.append(f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end" class="axis">{value:.0f}</text>')
    for run in runs:
        x = left + (plot_w/2 if len(runs)==1 else plot_w*(run-1)/(len(runs)-1))
        output.append(f'<text x="{x:.1f}" y="{height-12}" text-anchor="middle" class="axis">Run {run}</text>')
    for idx, sequence in enumerate(sequences):
        points = []
        for run in runs:
            row = next((x for x in rows if int(x["run"]) == run and x["sequence"] == sequence), None)
            if row is not None:
                x = left + (plot_w/2 if len(runs)==1 else plot_w*(run-1)/(len(runs)-1))
                y = top + plot_h - plot_h*int(row["count"])/max_y
                points.append((x,y,int(row["count"])))
        color = palette[idx % len(palette)]
        if points:
            coords = " ".join(f"{x:.1f},{y:.1f}" for x,y,_ in points)
            output.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2.5"/>')
            for x,y,count in points:
                output.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{color}"><title>Sequence {sequence}: {count} findings</title></circle>')
        legend_y = 18 + (idx//5)*18
        legend_x = left + (idx%5)*145
        output.append(f'<circle cx="{legend_x}" cy="{legend_y-4}" r="4" fill="{color}"/><text x="{legend_x+8}" y="{legend_y}" class="axis">{_e(sequence)}</text>')
    output.append("</svg>")
    return "".join(output)


def render_management_dashboard_html(metrics):
    """Render a standalone HTML management report with inline SVG and no network assets."""
    modules = metrics.get("by_module", [])
    reviewers = metrics.get("reviewer_performance", [])
    sequences = metrics.get("sequence_trend", [])
    heat = metrics.get("module_heatmap", [])
    module_names = sorted({row["module"] for row in heat})
    sequence_names = sorted({row["sequence"] for row in heat})
    heat_map = {(row["sequence"], row["module"]): row["count"] for row in heat}
    max_heat = max(heat_map.values(), default=1)
    heat_rows = []
    for sequence in sequence_names:
        cells = [f'<th scope="row">{_e(sequence)}</th>']
        for module in module_names:
            count = heat_map.get((sequence, module), 0)
            intensity = count / max_heat
            opacity = .08 + .72 * intensity
            cells.append(f'<td data-module="{_e(module)}" style="background:rgba(36,91,158,{opacity:.2f})" title="{_e(sequence)} / {_e(module)}: {count}">{count}</td>')
        heat_rows.append("<tr>" + "".join(cells) + "</tr>")
    heat_html = (
        '<table class="heatmap"><thead><tr><th>Sequence</th>' +
        "".join(f"<th>{_e(m)}</th>" for m in module_names) +
        "</tr></thead><tbody>" + "".join(heat_rows) + "</tbody></table>"
        if heat_rows else '<p class="empty">No sequence/module assignments are available.</p>'
    )
    reviewer_rows = "".join(
        "<tr>" + "".join([
            f"<td>{_e(item['reviewer'])}</td>",
            f"<td>{item['assigned']}</td>", f"<td>{item['resolved']}</td>",
            f"<td>{item['open']}</td>", f"<td>{item['resolution_rate_pct']:.1f}%</td>",
            f"<td>{_e(item['avg_turnaround_hours'] if item['avg_turnaround_hours'] is not None else 'n/a')}</td>",
            f"<td>{_e(item['median_turnaround_hours'] if item['median_turnaround_hours'] is not None else 'n/a')}</td>",
        ]) + "</tr>" for item in reviewers
    ) or '<tr><td colspan="7">No reviewer assignments in this report.</td></tr>'
    status = metrics.get("review_status", {})
    score = metrics.get("quality_score", {})
    latest = metrics.get("latest", {})
    rules = metrics.get("top_rules", [])
    rule_rows = "".join(f"<tr><td>{_e(x['rule_id'])}</td><td>{x['count']}</td></tr>" for x in rules) or '<tr><td colspan="2">No triggered rules.</td></tr>'
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Open eCTD Validator | Management Dashboard</title>
<style>
:root{{font-family:Inter,Segoe UI,Arial,sans-serif;color:#172438;background:#f5f7fb}}*{{box-sizing:border-box}}
body{{margin:0;padding:28px;max-width:1440px;margin:auto}}header{{display:flex;justify-content:space-between;align-items:flex-start;gap:20px;flex-wrap:wrap}}
h1{{margin:0 0 6px;font-size:27px}}h2{{font-size:18px;margin:0 0 14px}}h3{{font-size:15px}}
.muted,.axis,.empty{{color:#66758b}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;margin:22px 0}}
.card,section{{background:white;border:1px solid #e1e7f0;border-radius:12px;padding:18px;box-shadow:0 2px 8px #1c35500a}}
.metric{{font-size:28px;font-weight:700;margin-top:8px}}section{{margin:16px 0}}.two{{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:16px}}
.chart{{width:100%;height:auto;overflow:visible}}.axis{{font-size:11px}}.value{{font-size:11px;fill:#34445b}}.gridline{{stroke:#e7ebf2;stroke-width:1}}.bar{{fill:#3977b8}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{text-align:left;padding:9px;border-bottom:1px solid #e8edf4}}th{{background:#f7f9fc}}td{{font-variant-numeric:tabular-nums}}
.heatmap td{{text-align:center;min-width:55px;font-weight:600}}input{{padding:9px;border:1px solid #cbd5e1;border-radius:7px;margin:0 0 10px;width:min(100%,320px)}}
.notice{{padding:12px;background:#f0f4f9;border-left:4px solid #718096;border-radius:4px;font-size:13px}}
@media print{{body{{background:white;padding:0}}.card,section{{box-shadow:none;break-inside:avoid}}}}
</style></head><body>
<header><div><h1>Regulatory Publishing | Management Dashboard</h1><div class="muted">Open eCTD Validator · Locally generated analytics · {_e(metrics.get('generated_at') or 'Latest available run')}</div></div>
<div class="muted">Saved validation runs: <strong>{metrics.get('run_count',0)}</strong></div></header>
<div class="grid">
<div class="card">Latest findings<div class="metric">{latest.get('total_findings',0)}</div></div>
<div class="card">Errors<div class="metric">{latest.get('errors',0)}</div></div>
<div class="card">Warnings<div class="metric">{latest.get('warnings',0)}</div></div>
<div class="card">Operational score<div class="metric">{score.get('score',0):.1f}/100</div></div>
</div>
<div class="two"><section><h2>Finding trends by sequence</h2>{_sequence_svg(sequences)}</section>
<section><h2>Finding distribution by CTD module</h2>{_svg_bar_chart(modules,'module','count',title='Findings by CTD module')}</section></div>
<section><h2>Sequence × module heatmap</h2><p class="muted">Cell intensity and value represent finding counts from the latest saved run.</p>{heat_html}</section>
<div class="two"><section><h2>Reviewer performance</h2><input id="reviewerFilter" type="search" placeholder="Filter reviewer names…">
<table id="reviewerTable"><thead><tr><th>Reviewer</th><th>Assigned</th><th>Resolved / accepted</th><th>Open / in review</th><th>Completion</th><th>Average hours</th><th>Median hours</th></tr></thead><tbody>{reviewer_rows}</tbody></table></section>
<section><h2>Review status distribution</h2>{_svg_bar_chart([{"status":k,"count":v} for k,v in status.items()],"status","count",title="Reviewer status distribution")}
<h3>Most frequently triggered rules</h3><table><thead><tr><th>Rule ID</th><th>Findings</th></tr></thead><tbody>{rule_rows}</tbody></table></section></div>
<section><h2>Methodology and interpretation</h2><p><strong>Operational score:</strong> {_e(score.get('method',''))}. Penalty: {_e(score.get('penalty',0))}. Severity weights and review-status multipliers are configurable in the desktop dashboard.</p>
<p class="notice">{_e(score.get('disclaimer','Not a regulatory compliance score.'))} {_e(metrics.get('disclaimer',''))} Counts cover selected implemented checks only. Unassigned sequence or module paths are not guessed.</p>
<p class="muted">This file is self-contained. Charts are inline SVG; no external scripts, fonts, services or submission files are required.</p></section>
<script>
document.getElementById('reviewerFilter').addEventListener('input',function(){{const q=this.value.toLowerCase();document.querySelectorAll('#reviewerTable tbody tr').forEach(r=>{{r.hidden=!r.cells[0].textContent.toLowerCase().includes(q)}})}});
</script></body></html>"""


def write_management_html(metrics, destination):
    path = Path(destination)
    path.write_text(render_management_dashboard_html(metrics), encoding="utf-8")
    return path


def _safe_writerow(writer, row):
    safe = ["'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@", chr(9), chr(13))) else value for value in row]
    writer.writerow(safe)


def write_management_csv(metrics, destination):
    """Write a single long-form CSV containing all management dashboard series."""
    path = Path(destination)
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        _safe_writerow(writer, ["section", "dimension_1", "dimension_2", "value", "detail"])
        for key, value in metrics.get("latest", {}).items():
            _safe_writerow(writer, ["latest_summary", key, "", value, "Latest validation run"])
        for status, count in metrics.get("review_status", {}).items():
            _safe_writerow(writer, ["review_status", status, "", count, "Latest run"])
        for row in metrics.get("sequence_trend", []):
            _safe_writerow(writer, ["sequence_trend", row["sequence"], f"run_{row['run']}", row["count"], row.get("generated_at", "")])
        for row in metrics.get("by_module", []):
            _safe_writerow(writer, ["module_distribution", row["module"], "", row["count"], "Latest run"])
        for row in metrics.get("module_heatmap", []):
            _safe_writerow(writer, ["module_heatmap", row["sequence"], row["module"], row["count"], "Latest run"])
        for row in metrics.get("top_rules", []):
            _safe_writerow(writer, ["rule_frequency", row["rule_id"], "", row["count"], "Latest run"])
        for row in metrics.get("reviewer_performance", []):
            _safe_writerow(writer, ["reviewer_performance", row["reviewer"], "assigned", row["assigned"], ""])
            _safe_writerow(writer, ["reviewer_performance", row["reviewer"], "resolved", row["resolved"], ""])
            _safe_writerow(writer, ["reviewer_performance", row["reviewer"], "open", row["open"], ""])
            _safe_writerow(writer, ["reviewer_performance", row["reviewer"], "resolution_rate_pct", row["resolution_rate_pct"], ""])
            _safe_writerow(writer, ["reviewer_performance", row["reviewer"], "avg_turnaround_hours", row["avg_turnaround_hours"] if row["avg_turnaround_hours"] is not None else "", ""])
    return path
