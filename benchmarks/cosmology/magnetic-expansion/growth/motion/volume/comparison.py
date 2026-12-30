"""Compare archived growth responses and draw the moving-guide subset as SVG."""
from html import escape
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def read(name):
    return json.loads((HERE/name).read_bytes())


def compare():
    study = read("results.json")
    previous = {k.replace("product", "volume"): v for sub in ("product", "half")
                for k, v in read("../"+sub+"/results.json")["cases"].items()}
    reference = read("../half/contrast.json")["contrasts"]
    new = study["cases"]
    if set(new) != set(previous) or len(new) != 40 or len(study["softening"]) != 16:
        raise ValueError("unmatched archives")
    data = {}
    for key, entry in study["softening"].items():
        old = reference[key.replace("volume", "product-e32")]
        data[key] = {s: [old[s]["change"], entry["growth"][s], old[s]["predicted"]]
                     for s in ("gas", "dm")}
    for species in ("gas", "dm"):
        rows = [r[species] for r in data.values()]
        print(species, "positive", sum(b > 0 for a, b, t in rows),
              "closer to predicted change", sum(abs(b-t) < abs(a-t) for a, b, t in rows),
              "of", len(rows), file=sys.stderr)
    for n in (8, 16):
        for eps in (16, 32):
            keys = [k for k in new if f"-{n}-" in k and ("e32" in k) == (eps == 32)]
            def errors(table, k):
                row = table[k]
                return [row["growth"][s]["relative_error"] for s in ("gas", "dm")] + [
                    abs(row["endpoint_defect"])]
            changes = [sum(errors(new, k)[i] < errors(previous, k)[i] for k in keys)
                       for i in range(3)]
            print(n, f"1/{eps}", "smaller gas, dark and energy errors", changes,
                  "of", len(keys), file=sys.stderr)
    return data


def figure(data):
    ink, gray, blue, red = "#132D44", "#485D70", "#007470", "#AD472A"
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="528" '
           'viewBox="0 0 1020 528" role="img" aria-labelledby="title description">',
           '<title id="title">Growth response to halving the gravitational softening</title>',
           '<desc id="description">Integrated volume forces give positive gas growth '
           'changes at both resolutions, closer to the dotted two-fluid prediction. '
           'Dark matter growth changes are positive for both methods.</desc>',
           '<rect width="1020" height="528" fill="white"/>',
           '<g font-family="Helvetica,Arial,sans-serif">']
    put = out.append

    def label(x, y, text, size=16, color=gray, weight=400, anchor="start"):
        put(f'<text x="{x:.2f}" y="{y}" text-anchor="{anchor}" font-weight="{weight}" '
            f'font-size="{size}" fill="{color}">{escape(text)}</text>')

    def line(x, y, xx, yy, color, width=1, dash="none"):
        put(f'<line x1="{x:.2f}" x2="{xx:.2f}" y1="{y}" y2="{yy}" '
            f'stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}"/>')

    def marker(x, y, integrated):
        if integrated:
            put(f'<path d="M{x:.2f},{y-8}l8,8 -8,8 -8,-8Z" fill="{blue}"/>')
        else:
            put(f'<circle cx="{x:.2f}" cy="{y}" r="6.5" fill="{red}"/>')

    def pos(value):
        return 698+65*value

    label(38, 44, "Halving the softening raises gas growth with volume forces", 27, ink, 700)
    label(38, 76, "Change in growth factor in thousandths as ε falls from 1/16 to 1/32 of the box", 19)
    for x, name, integrated in [(48, "Centroid force", False), (239, "Volume force", True)]:
        marker(x, 115, integrated)
        label(x+17, 121, name, 17, ink)
    line(420, 103, 420, 126, gray, 2, "4 3")
    label(436, 121, "Two-fluid prediction", 17, ink)
    for t in range(-8, 4):
        x = pos(t)
        line(x, 153, x, 429, "#8BA1AF" if t == 0 else "#E1E9EB", 2 if t == 0 else 1)
        label(x, 455, str(t).replace("-", "−"), 15, anchor="middle")
    for s, name, top in [("gas", "Gas", 154), ("dm", "Dark matter", 302)]:
        label(38, top+15, name, 18, ink, 700)
        for i, n in enumerate((8, 16)):
            y = top+47+i*51
            label(56, y+6, str(n)+"³", 18, ink)
            a, b, target = [z*1000 for z in data[f"planes-volume-warm-guide-{n}-64"][s]]
            left, right = sorted([a, b])
            line(pos(left), y, pos(right), y, "#9DABB6", 3)
            for start in (-23, 11):
                line(pos(target), y+start, pos(target), y+start+12, gray, 2, "4 3")
            for z, color, integrated in ((a, red, False), (b, blue, True)):
                marker(pos(z), y, integrated)
                side = -1 if z == left else 1
                label(pos(z)+13*side, y+6, f"{z:+.3f}".replace("-", "−"), 16,
                      color, 700, "end" if side < 0 else "start")
    line(38, 280, 974, 280, "#CEDADD")
    label(38, 502, "Moving Voronoi planes   ·   Transverse guide field   ·   64 synchronized steps   ·   a = 0.25 to 0.3125", 16)
    put('</g></svg>')
    return "\n".join(out)


if __name__ == "__main__":
    print(figure(compare()))
