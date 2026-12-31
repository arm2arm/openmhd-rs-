"""Standalone, offline view of the paired UV clocks. Render on REANA."""
import csv
from hashlib import sha256
from html.parser import HTMLParser
import json
from math import ceil
from pathlib import Path
import sys


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def signed(value):
    return "—" if value is None else f"{value:+.2%}".replace("-", "−")


def chart(groups, field, title, unit, seed):
    scale = 1e9 if field == "formed_msun" else 1
    maximum = max(float(r[field])/scale for rows in groups.values() for r in rows)
    top = max(1, ceil(2*maximum)/2) if scale > 1 else max(2, ceil(maximum/2)*2)
    last = max(float(rows[-1]["Myr"]) for rows in groups.values())
    svg = [f'<figure><h3>{title}</h3><span>{unit}</span>',
           f'<svg role="img" aria-label="{title}, seed {seed}" viewBox="0 0 510 278">']
    ticks = 4 if scale > 1 or top >= 4 else 2
    for i in range(ticks+1):
        y = 216-186*i/ticks
        svg.append(f'<path class="grid" d="M56 {y}H488"/><text x="45" y="{y+5}" '
                   f'text-anchor="end">{top*i/ticks:.3g}</text>')
    for i in range(7):
        x = 56+72*i
        svg.append(f'<text x="{x}" y="239" text-anchor="middle">{10*i}</text>')
    svg.append('<text x="272" y="267" text-anchor="middle">Time since z = 4 (Myr)</text>')
    for n, mode in ((27, "zero"), (27, "fine"), (54, "zero"), (54, "fine")):
        points = ["M56 216"]
        marks = []
        color = "#26445f" if mode == "zero" else "#bd4b2a"
        label = "Zero UV" if mode == "zero" else "Synthetic UV"
        dash = ' stroke-dasharray="6 4"' if n == 27 else ""
        for row in groups[n,mode]:
            time, value = float(row["Myr"]), float(row[field])/scale
            x, y = 56+432*time/60, 216-186*value/top
            points.append(f"H{x:.3f}V{y:.3f}" if field == "stars" else f"L{x:.3f} {y:.3f}")
            marks.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="3" fill="{color}">'
                         f'<title>{label}, {n} steps · {time:.2f} Myr · {value:.5g} {unit}</title>'
                         '</circle>')
        path = " ".join(points)
        svg.append(f'<g class="curve {mode} n{n}"><path stroke="{color}" d="{path}" '
                   f'fill="none" stroke-width="2.6"{dash}/>{"".join(marks)}</g>')
    if not 57.9 < last < 58:
        raise ValueError("elapsed time")
    return "".join(svg)+"</svg></figure>"


def panel(seed, rows, report):
    groups = {(n, mode): [r for r in rows if int(r["seed"]) == seed and int(r["steps"]) == n
                          and r["background"] == mode and int(r["side"]) == 64]
              for n in (27, 54) for mode in ("zero", "fine")}
    if any(len(part) != n for (n, _), part in groups.items()):
        raise ValueError("incomplete chart")
    mass = chart(groups, "formed_msun", "Gross stellar formation", "10⁹ M☉", seed)
    stars = chart(groups, "stars", "Sampled star particles", "Particles", seed)
    detail = []
    for n in (27, 54):
        for mode, name in (("zero", "Zero UV"), ("fine", "Synthetic UV")):
            v = report["runs"][f"pair-{mode}-{n}-{seed}"]
            detail.append(f'<tr><th>{name}</th><td>{n}</td><td>{v["formed_msun"]/1e9:.4f}</td>'
                          f'<td>{v["stars"]}</td><td>{v["thermal"]/1e6:.4f}</td>'
                          f'<td>{v["dense_cells"]}</td></tr>')
    return f"""<section class="panel s{seed}"><h3 class="only-print">Seed {seed}</h3>
<div class="plots">{mass}{stars}</div><div class="table"><table><thead>
<tr><th>Background</th><th>Steps</th><th>Formed (10⁹ M☉)</th><th>Stars</th>
<th>Heat (10⁶ units)</th><th>Dense cells</th></tr></thead>
<tbody>{"".join(detail)}</tbody></table></div></section>"""


STYLE = """
*{box-sizing:border-box}body{background:#f1f5f2;color:#17333d;font:16px/1.53 system-ui,sans-serif;
margin:0;font-variant-numeric:tabular-nums}main{max-width:1080px;padding:4.5vw 3.6vw;margin:auto}
header{border-top:5px solid #006f68;padding-top:18px}h1,h2,h3{line-height:1.13}
h1{font-size:clamp(31px,5.3vw,60px);letter-spacing:-.043em;font-weight:650;margin:20px 0;
max-width:930px}h2{font-size:clamp(23px,3vw,33px);letter-spacing:-.02em;margin:40px 0 12px}
h3{font-size:18px;margin:0 0 3px}p{max-width:80ch}header p{font-size:19px}
small,.meta,figure span{font-size:13px;font-weight:550;color:#48616b}.meta{letter-spacing:.11em}
b{color:#006a65}.table,figure{background:#fff;border:1px solid #d5e0dc;border-radius:10px;overflow:auto}
table{width:100%;border-collapse:collapse;font-size:15px;white-space:nowrap}th,td{text-align:right;
border-bottom:1px solid #e1e9e5;padding:11px 15px}th:first-child{text-align:left}
thead th{font-size:13px;background:#e8efeb;color:#37555e}tbody tr:last-child>*{border-bottom:0}
fieldset{border:0;padding:0;min-width:0;margin:20px 0}legend{font-weight:600;padding:0;margin-bottom:8px}
input{position:absolute;opacity:0;width:1px;height:1px}label{cursor:pointer;display:inline-block;
background:#fff;border:1px solid #b5c5c6;padding:6px 14px;border-radius:24px;
margin:0 4px 8px 0;font-weight:600;font-size:15px}input:checked+label{background:#165d5b;color:white;
border-color:#165d5b}input:focus-visible+label{outline:3px solid #d07739;outline-offset:3px}
.plots{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(345px,100%),1fr));gap:14px;
margin:12px 0}figure{padding:18px;margin:0}svg{display:block;width:100%;height:auto;margin-top:8px}
.grid{stroke:#dbe4e2}svg text{font:15px system-ui,sans-serif;fill:#415664}svg circle{opacity:0}
circle:hover{opacity:1;stroke:#fff;stroke-width:1}footer{margin-top:32px;border-top:1px solid #96b1ae;
padding-top:16px;font-size:14px;color:#395764}.panel,.only-print{display:none}
#r17:checked~.s17,#r18:checked~.s18,#r19:checked~.s19{display:block}
#c27:not(:checked)~.panel .n27,#c54:not(:checked)~.panel .n54,
#dark:not(:checked)~.panel .zero,#light:not(:checked)~.panel .fine{display:none}
.line{display:inline-block;width:19px;border-top:3px solid;vertical-align:middle;margin-right:6px}
.coarse{border-top-style:dashed}.tone{background:#fff;color:#17333d}
#dark:checked+label{background:#26445f;border-color:#26445f}
#light:checked+label{background:#bd4b2a;border-color:#bd4b2a}
@media print{body{background:white}main{padding:0}.panel,.only-print{display:block}
.panel{break-inside:avoid}.panel .curve{display:inline!important}label,legend{display:none}}
"""


def render(report):
    if not report["matched"] or digest("evolution.csv") != report["evolution_csv"]:
        raise ValueError("unverified replay or time series")
    with Path("evolution.csv").open() as stream:
        samples = list(csv.DictReader(stream))
    bands = []
    for n in ("27", "54"):
        g = report["ensemble"][n]
        bands.append(f'<tr><th>{n}</th><td>{signed(g["thermal"]["mean"])}</td>'
                     f'<td>{signed(g["formed_msun"]["mean"])}</td>'
                     f'<td>{signed(g["formed_msun"]["minimum"])} to '
                     f'{signed(g["formed_msun"]["maximum"])}</td></tr>')
    shifts = []
    for seed in (17, 18, 19):
        bg = {r["steps"]: r for r in report["background"] if r["side"] == 64 and r["seed"] == seed}
        dt = {r["background"]: r for r in report["refinement"] if r["side"] == 64 and r["seed"] == seed}
        shifts.append(f'<tr><th>{seed}</th><td>{signed(bg[27]["formed_msun"])}</td>'
                      f'<td>{signed(bg[54]["formed_msun"])}</td>'
                      f'<td>{signed(dt["zero"]["formed_msun"])}</td>'
                      f'<td>{signed(dt["fine"]["formed_msun"])}</td></tr>')
    controls = "".join(f'<input type="radio" name="seed" id="r{i}"'
                       f'{" checked" if i == 17 else ""}><label for="r{i}">Seed {i}</label>'
                       for i in (17, 18, 19))
    panels = "".join(panel(i, samples, report) for i in (17, 18, 19))
    low = [v for k, v in report["runs"].items() if "low-" in k]
    if len(low) != 4:
        raise ValueError("density control")
    births = sum(v["stars"] for v in low)
    dense = max(v["dense_cells"] for v in low)
    accreted = max(v["accreted_msun"] for v in report["runs"].values())
    lo = min(v["thermal"]["minimum"] for v in report["ensemble"].values())
    hi = max(v["thermal"]["maximum"] for v in report["ensemble"].values())
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UV at matched source times · OpenMHD-RS</title><style>{STYLE}</style><main><header>
<div class="meta">OPENMHD-RS &nbsp; / &nbsp; C3 &nbsp; / &nbsp; 30 DEC 2026</div>
<h1>What changes when the gas follows the same clock?</h1>
<p>In six matched pairs at 64³, switching on synthetic ultraviolet radiation changed
the final gas thermal energy by <b>{signed(lo)} to {signed(hi)}</b>. Each pair started
from the same gas and dark matter at redshift four, used the same stellar seed
and ran for 57.93 million years.</p></header>
<h2>Switching on UV at fixed times</h2>
<p>Each row averages the three paired percentage changes. The range shows the
variation across seeds. Gross stellar formation measures the integrated formation
rate before mass return. It can change even when the sampled particle count stays fixed.</p>
<div class="table"><table><thead><tr><th>Steps</th><th>Gas heat</th><th>Gross formation</th>
<th>Formation range</th></tr></thead><tbody>{"".join(bands)}</tbody></table></div>
<h2>Follow one stellar seed</h2>
<p>The 54-step schedule bisects every interval in the 27-step schedule in scale factor.
At each endpoint, the code can draw new stars. Gravity keeps its adaptive particle bins.</p>
<fieldset><legend>Select a seed and toggle the curves</legend>{controls}<br>
<input type="checkbox" id="dark" checked><label for="dark">Zero UV</label>
<input type="checkbox" id="light" checked><label for="light">Synthetic UV</label>
<input type="checkbox" id="c27" checked><label for="c27"><span class="line coarse"></span>27 steps</label>
<input type="checkbox" id="c54" checked><label for="c54"><span class="line"></span>54 steps</label>
{panels}</fieldset>
<small>Point to a sample for its value. Curves can coincide. The table shows all four runs for the selected seed.</small>
<h2>How much does timing matter?</h2>
<p>The first two columns compare UV with zero UV at the same times. The last two
compare 54 with 27 steps at the same UV setting. All entries measure changes in
gross stellar formation at 64³.</p>
<div class="table"><table><thead><tr><th>Seed</th><th>UV at 27</th><th>UV at 54</th>
<th>More steps, zero UV</th><th>More steps, UV</th></tr></thead><tbody>{"".join(shifts)}</tbody></table></div>
<h2>How far the result travels</h2>
<p>The four 32³ runs produced {births} stellar particles in total. The largest final count
of cells above the density threshold was {dense} at this resolution. The maximum growth
of any seeded black hole through gas accretion was {accreted:.3g} M☉.
These small samples leave galaxy population convergence open. The uniform UV
history is synthetic, and the dense gas pressure calibration remains unresolved.</p>
<footer>The repeated 27-step UV run reproduced the uninterrupted gas, dark matter,
stars and source history byte for byte. Across all sixteen runs, the maximum
relative baryon error was {report["max_baryon_error"]:.2e}. The largest scaled thermal
source residual was {report["max_energy_error"]:.2e}.<br>
Periodic 50 Mpc/h volume · a = 0.2 to 0.205 · h = 0.678 · 8 MPI ranks · energy unit
(10¹⁰ M☉/h)(km/s)² · build {report["revision"][:9]}.</footer></main></html>"""
    HTMLParser().feed(page)
    if page.count('<svg ') != 6 or page.count('<g class="curve ') != 24 or page.count('<table>') != 5:
        raise ValueError("report layout")
    Path("paired.html").write_text(page)


if __name__ == "__main__":
    if digest(__file__) != sys.argv[1] or digest("summary.json") != sys.argv[2]:
        raise ValueError("unverified report inputs")
    render(json.loads(Path("summary.json").read_bytes()))
    print("Verified", digest("paired.html"))
