"""Display the preselected disjoint encounters and both components of the comparison."""
import gzip
import json
from math import ceil, log2

from score import HERE, MODES, check_cases, summarize


def label(x, y, text, size=16, colour="#213449", weight=400, align="start"):
    print(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
          f'font-weight="{weight}" fill="{colour}">{text}</text>')


def chart(result):
    groups = []
    for mode in MODES:
        for epoch, group in result["epochs"].items():
            items = [p for p in group["pairs"] if p["choice"] == "selected" and p["direction"] == mode]
            if items:
                groups.append((mode, epoch, items))
    numbers = [p["scores"][mode][f] for mode, _, rows in groups for p in rows
               for f in ("x_ratio","q_ratio")]
    extent = max(1,ceil(max(abs(log2(q)) for q in numbers)))
    stride = ceil(extent/3)
    scale = 134./extent
    panels = [(456, "x_ratio", "Position"), (864, "q_ratio", "Canonical momentum")]
    print('<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="1100" '
          'viewBox="0 0 1100 1100" font-family="Arial, Helvetica, sans-serif">')
    print('<title>Effect of delaying one clock change for each crossing direction</title>')
    print('<desc>Each pair compares its direction’s delay with the ordinary clock, '
          'measuring deviations from the same finer local integration.</desc>')
    print('<rect width="1100" height="1100" fill="#ffffff"/>')
    label(30, 43, "Does a one-interval delay bring each pair closer to the reference?", 27, weight=700)
    label(30, 75, "Each dot compares the delayed and ordinary timestep rules on the same pair. The reference uses η/64.", 18)
    label(30, 106, "Closer to the reference", 16, "#00796f", 700)
    label(254, 106, "Farther from the reference", 16, "#a0451f", 700)
    label(1070, 106, "1 = unchanged RMS difference", 16, align="end")
    label(32, 158, "Particle IDs", 18, weight=700)
    for center,_,title in panels:
        label(center, 142, title, 18, weight=700, align="middle")
        for power in range(-(extent//stride)*stride,extent+1,stride):
            label(center+scale*power, 166, f"{2**power:.3g}", 14, align="middle")
    y = 193
    for mode, epoch, items in groups:
        a = "0.354" if epoch == "s1" else "0.595"
        print(f'<rect x="22" y="{y-17}" width="1056" height="26" rx="3" fill="#eaf0f6"/>')
        label(32, y+2, f"{mode.capitalize()} crossing at a = {a}", 16, weight=700)
        for center,_,_ in panels:
            print(f'<path d="M {center} {y+12} v {24*len(items)}" stroke="#688196" stroke-width="1.3"/>')
        for p in items:
            y += 24
            label(34, y+4, f'{p["first"]} – {p["second"]}')
            for center,field,_ in panels:
                ratio = p["scores"][mode][field]
                x = center+log2(ratio)*scale
                colour = "#00796f" if ratio < 1 else ("#a0451f" if ratio > 1 else "#607287")
                print(f'<path d="M {center} {y-1} H {x:.4f}" stroke="{colour}" stroke-width="2"/>')
                print(f'<circle cx="{x:.4f}" cy="{y-1}" r="4.6" fill="{colour}"/>')
                label(center+202, y+4, f"{ratio:.3f}", 15, colour, 600, "end")
        y += 37
    label(30, 1047, "Ratio = RMS with the delay divided by RMS with the ordinary rule. Both axes use a logarithmic scale.", 16)
    label(30, 1075, "Pairs share no members. Direct-force neighbourhoods are separated at each midpoint.", 16, "#53667b")
    print("</svg>")


if __name__ == "__main__":
    cases, selection = check_cases()
    chart(summarize(json.loads(gzip.decompress((HERE/"endpoints.json.gz").read_bytes())), selection, cases))
