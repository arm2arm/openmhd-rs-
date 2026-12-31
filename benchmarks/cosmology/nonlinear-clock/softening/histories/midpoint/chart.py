"""Generate a chart from the retained vector differences with no external packages."""
from compare import collect, summarize


def label(x, y, text, size=17, weight=400, colour="#213449", align="start"):
    print(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
          f'font-weight="{weight}" fill="{colour}">{text}</text>')


def chart(result):
    focus = result["neighbours"][0]["id"]
    groups = [
        ("Compare with one PM step", [
            ("refresh-coarse", "Two PM steps, refresh bins"),
            ("hold-coarse", "Two PM steps, keep bins")]),
        ("Change only the midpoint assignment", [
            ("refresh-hold", "Refresh all bins"),
            ("only-hold", f"Refresh only {focus}"),
            ("refresh-except", f"Refresh {focus} with others updated")]),
        ("Change the remaining clocks", [
            ("refresh-only", f"With {focus} updated"),
            ("except-hold", f"With {focus} held fixed"),
            ("interaction", "Difference between these vectors")])]
    width = 216
    print('<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="660" '
          'viewBox="0 0 1060 660" font-family="Arial, Helvetica, sans-serif">')
    print('<title>Effect of changing one neighbour’s clock at the PM midpoint</title>')
    print('<desc>Bars give magnitudes on particle 246757 and RMS magnitudes on all 19 IDs. '
          'Each column has its own linear scale, starting at zero.</desc>')
    print('<rect width="1060" height="660" fill="white"/>')
    label(26, 40, "How much does one neighbour’s longer timestep change q?", 27, 700)
    label(26, 74, "Change in canonical momentum per unit mass, in m/s. Each column has a separate linear scale.", 17)
    cases = [k for _, rows in groups for k, _ in rows]
    columns = [(390, "target", "Particle 246757", "#006e73"), (720, "rms", "RMS across 19 IDs", "#365da3")]
    scales = {}
    for offset, group, title, colour in columns:
        label(offset, 120, title, 19, 700, colour)
        scales[group] = max(result["stats"][k][group]["q"] for k in cases)
    y = 156
    for heading, rows in groups:
        print(f'<rect x="22" y="{y-22}" width="1016" height="32" fill="#eef2f6" rx="4"/>')
        label(32, y, heading, 17, 700)
        for key, text in rows:
            y += 42
            label(32, y, text)
            for x, group, _, colour in columns:
                q = result["stats"][key][group]["q"]
                w = width*q/scales[group] if scales[group] else 0
                print(f'<rect x="{x}" y="{y-13}" width="{width}" height="13" fill="#edf1f4"/>')
                print(f'<rect x="{x}" y="{y-13}" width="{w:.5f}" height="13" fill="{colour}"/>')
                label(x+302, y, f"{1000*q:.4g}", 16, 600, colour, "end")
        y += 49
    label(26, 637, "The bars show norms of vector differences. Their lengths do not add.", 16, colour="#53667b")
    print("</svg>")


if __name__ == "__main__":
    chart(summarize(*collect()))
