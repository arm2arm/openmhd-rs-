"""Show which of the selected trajectories separate by more than the softening."""
from positions import CLOCKS, distance, extract, ids, links


def label(x, y, text, size=16, color="#1e3348", weight=400, align="middle"):
    print(f'<text x="{x}" y="{y}" text-anchor="{align}" font-weight="{weight}" '
          f'font-size="{size}" fill="{color}">{text}</text>')


def chart():
    data = extract()

    def offset(stage, clock, i):
        x = data[f"a{stage}-coarse"][i]["x"]
        return 1000 * distance(x, data[f"a{stage}-{clock}"][i]["x"])

    leaders = {i: leader for leader, a, b in links() for i in (a, b)}
    by_clock = [{i for i in ids() if offset(2, clock, i) > 20} for clock in CLOCKS[1:]]
    if any(group != by_clock[0] for group in by_clock) or len(by_clock[0]) != 9:
        raise ValueError("unexpected samples")
    order = sorted(ids(), key=lambda i: (i not in by_clock[0], leaders[i], i))
    print('<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="800" '
          'viewBox="0 0 1040 800" font-family="Arial, Helvetica, sans-serif">')
    print('<title>Distance of each selected particle from its coarse trajectory</title>')
    print('<desc>The three clock refinements give the same nine IDs above 20 comoving kpc/h '
          'at the middle epoch. None exceeds this distance at the first and all do at the last.</desc>')
    print('<rect width="1040" height="800" fill="#ffffff"/>')
    label(26, 38, "The same nine IDs exceed the softening distance at a = 0.595",
          27, weight=700, align="start")
    label(26, 69, "Distance from the same particle in the coarse run, in comoving kpc/h. "
          "Each column changes the clock settings.", 17, align="start")
    grey = "#52677b"
    label(50, 145, "Halo", color=grey)
    label(138, 145, "ID", color=grey)
    for t, epoch in enumerate(("0.354", "0.595", "1.000")):
        x = 186 + 282*t
        label(x+132, 112, f"a = {epoch}", 19, weight=700)
        for k, clock in enumerate(("Local", "PM", "Joint")):
            label(x+43+k*88, 145, clock, color=grey)
    for j, i in enumerate(order):
        y = 157 + 30*j + 8*(j >= 9)
        label(50, y+19, leaders[i], 15, grey)
        label(138, y+19, i, 16, weight=700)
        for t in range(3):
            for k, clock in enumerate(CLOCKS[1:]):
                x = 186 + 282*t + 88*k
                d = offset(t+1, clock, i)
                fill = "#f0f5fa" if d <= 20 else "#bb5327"
                number = f"{d:.4f}" if d < .1 else f"{d:.2f}" if d < 10 else f"{d:.1f}"
                print(f'<rect x="{x}" y="{y}" width="86" height="28" fill="{fill}"/>')
                label(x+43, y+19, number, 16, "#142d46" if d <= 20 else "#ffffff")
    print('<rect x="26" y="754" width="17" height="17" fill="#bb5327"/>')
    label(54, 769, "Above ε = 20 comoving kpc/h. The halo labels refer to the two coarse groups "
          "selected from the final catalogue.", 16, align="start")
    print("</svg>")


if __name__ == "__main__":
    chart()
