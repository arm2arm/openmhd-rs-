"""Render the compact, offline public comparison on a REANA worker."""
import csv
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import sys


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def read(name):
    summary = json.loads(Path(name+".json").read_bytes())
    temps = json.loads(Path(name+"-measurements.json").read_bytes())
    if temps["summary"] != digest(name+".json") or temps["reduction"]["status"] != "finished":
        raise ValueError(name)
    return summary, temps["temperatures"]


LABEL = {"zero": "Zero UV", "public": "Synthetic UV", "fine": "Synthetic UV · finer clock"}
COLOR = {"zero": "#274969", "public": "#007f78", "fine": "#b44927"}


def plot(rows, title, ymax, unit, value):
    out = [f'<figure><h3>{title}</h3><div>{unit}</div>',
           f'<svg role="img" aria-label="{title} versus elapsed time" viewBox="0 0 510 278">']
    for i in range(5):
        y = 213-46*i
        out.append(f'<path d="M56 {y}H488" stroke="#d3dddb"/><text x="44" y="{y+5}" '
                   f'text-anchor="end">{ymax*i/4:g}</text>')
    for i in range(7):
        x = 56+72*i
        out.append(f'<text x="{x}" y="236" text-anchor="middle">{10*i}</text>')
    out.append('<text x="272" y="266" text-anchor="middle">Time since z = 4 (Myr)</text>')
    for k in LABEL:
        pts = [(0., 0.)]+[(float(row["Myr"]), value(row)) for row in rows if row["case"] == k]
        if not (len(pts) > 1 and all(0 <= t <= 60 and 0 <= v <= ymax for t, v in pts)):
            raise ValueError((k, title, max(v for _, v in pts)))
        points = [(56+7.2*t, 213-184*v/ymax) for t, v in pts]
        coords = " ".join(f"{x:.3f},{y:.3f}" for x, y in points)
        dash = {"zero": "", "public": ' stroke-dasharray="8 3"', "fine": ' stroke-dasharray="2 4"'}[k]
        out.append(f'<g class="{k}"><polyline points="{coords}" fill="none" stroke="{COLOR[k]}" '
                   f'stroke-width="3" stroke-linecap="round"{dash}/>')
        for (x, y), (t, v) in zip(points, pts):
            out.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="2.3" fill="{COLOR[k]}">'
                       f'<title>{LABEL[k]} · {t:.2f} Myr · {v:.5g}</title></circle>')
        out.append('</g>')
    return "".join(out)+'</svg></figure>'


def render():
    uv, temps = read("uv")
    if uv["csv"] != digest("evolution.csv"):
        raise ValueError("time series")
    with open("evolution.csv") as f:
        rows = list(csv.DictReader(f))
    panels = plot(rows, "Gross stellar formation", 1.6, "Cumulative mass (billion solar masses)",
                  lambda r: float(r["formed"])*10/.678)
    panels += plot(rows, "Net radiative loss", 40, "Cumulative energy (million box energy units)",
                   lambda r: (float(r["cooled"])-float(r["heated"]))/1.e6)
    controls = "".join(f'<label style="--ink:{COLOR[k]}"><input id="{k}" type="checkbox" checked>'
                       +text+'</label>' for k, text in LABEL.items())
    stats = ""
    for k, name in LABEL.items():
        v = uv["summaries"][k]
        temp = temps[k]["data"]
        stats += (f'<tr><th>{name}</th><td>{v["steps"]}</td><td>{v["stars"]}</td>'
                  f'<td>{v["mass_msun"]["formed"]/1.e9:.3f}</td>'
                  f'<td>{temp["temperatures_K"][2]:,.0f}</td><td>{temp["mass_mean_K"]:,.0f}</td></tr>')
    tables = ""
    for label, mesh in [("lower", "32³"), ("grids", "64³")]:
        summary, _ = read(label)
        if not all(summary["gates"].values()):
            raise ValueError("unreported threshold failure")
        for stage, name in [("coarse", "Coarse"), ("fine", "Fine")]:
            rates = summary[stage]
            values = "".join(f'<td>{100*rates[k]:+.3f}%</td>' if k in rates else '<td>Both zero</td>'
                             for k in ("thermal", "cooled", "heated", "expected"))
            tables += f'<tr><th>{mesh} · {name}</th>{values}</tr>'
    diff, finer = uv["uv_relative_to_zero"], uv["fine_relative_to_uv"]
    document = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenMHD-RS · Radiation and cooling at redshift four</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f6f2;color:#182f39;font:17px/1.53 system-ui,sans-serif}
main{max-width:1180px;margin:auto;padding:5vw 4vw}header{border-top:5px solid #007f78;padding:15px 0}
h1,h2,h3{line-height:1.13;letter-spacing:-.03em}h1{font-size:clamp(34px,5vw,63px);max-width:940px;margin:.45em 0}
h2{font-size:29px;margin-top:1.5em}h3{margin:0 0 .4em;font-size:21px}p{max-width:870px}
small,.meta{font-size:14px;color:#425e67}.meta{letter-spacing:.09em;font-weight:650}
.panels{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(420px,100%),1fr));gap:18px}
figure,.wrap{margin:0;padding:20px;background:white;border:1px solid #d5e0dc;border-radius:12px}
figure div,text{font:14px system-ui;fill:#3d5868;color:#3d5868}svg{display:block;width:100%}
label{color:var(--ink);font-weight:680;cursor:pointer;margin:4px 20px 14px 0;display:inline-flex;
align-items:center;font-size:15px}input{width:18px;height:18px;accent-color:var(--ink);margin-right:7px}
main:has(#zero:not(:checked)) .zero,main:has(#public:not(:checked)) .public,
main:has(#fine:not(:checked)) .fine{display:none}.wrap{overflow:auto;padding:10px 18px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:15px}
th,td{text-align:right;border-bottom:1px solid #d5e0dc;padding:11px 8px;white-space:nowrap}
th:first-child{text-align:left}thead th{color:#415e66;font-size:13px}tbody tr:last-child>*{border:0}
b{color:#007067}footer{margin-top:36px;border-top:1px solid #9db8b1;padding-top:20px}
</style><main><header><div class="meta">OPENMHD-RS &nbsp; / &nbsp; C3 &nbsp; / &nbsp; 30 DEC 2026</div>
<h1>What changed when we switched on ultraviolet heating?</h1>"""
    document += f"""<p>Over 57.93 million years, synthetic UV raised the final gas thermal energy by
<b>{diff["thermal"]:.2%}</b> on the 64³ mesh. Gross stellar formation shifted by
<b>{diff["formed"]:+.2%}</b>. Tightening the UV step limit changed that same stellar result by
<b>{finer["formed"]:+.2%}</b>. The clock sensitivity is too large to assign the smaller
difference to UV alone.</p></header>
<h2>Follow the three histories</h2><p>Toggle a curve or point to a sample for its value.
The standard and finer caps are 0.05 and 0.001 dex per step. The same seed gives
different draw opportunities when the number of steps changes.</p>{controls}
<div class="panels">{panels}</div>
<h2>How hot is the gas?</h2>
<div class="wrap"><table><thead><tr><th>64³ run</th><th>Steps</th><th>Star particles</th>
<th>Formed (10⁹ M☉)</th><th>Median (K)</th><th>Mass mean (K)</th></tr></thead><tbody>
{stats}</tbody></table></div>
<p>The cell median falls while the mass-weighted mean rises. Temperatures use one direct
hydrogen and helium decoder. For the two cells containing clouds each is a whole-cell
equivalent. The black hole gained no gas after seeding. A restart from 8 to 16 ranks
reproduced the physical rows and source history byte for byte.</p>
<h2>How closely do the cooling tables match?</h2>
<p>Each signed change is relative to the direct rate calculation on the same gas mesh
with the same synthetic UV. All four registered fine-grid limits passed at both resolutions.</p>
<div class="wrap"><table><thead><tr><th>Gas mesh · table</th><th>Final heat</th>
<th>Cooling</th><th>Heating</th><th>Expected locked mass</th></tr></thead><tbody>{tables}</tbody></table></div>
<p>The 32³ box had no cells above the formation threshold at the endpoint.
The 64³ box had 14. The table refinement test leaves galaxy population convergence open.</p>
<footer><small>Matched 50 Mpc/h parent volumes · a = 0.2 to 0.205 · particle block gravity ·
rank-owned gas and dark matter · box energy unit (10¹⁰ M☉/h)(km/s)² · h = 0.678.<br>
Synthetic illumination only. Metals are passive in these volumes. The separate one-zone
pressure check missed its target at all nine tested epochs. Physical FG20 input,
metal lines and magnetized galaxy formation remain unverified.</small></footer></main></html>"""
    HTMLParser().feed(document)
    if document.count("<polyline") != 6 or document.count("<table>") != 2:
        raise ValueError("incomplete chart")
    Path("radiation.html").write_text(document)


if __name__ == "__main__":
    if digest(__file__) != sys.argv[1]:
        raise ValueError("report source")
    render()
    print("Verified", digest("radiation.html"))
