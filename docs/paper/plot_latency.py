"""Draw the wave-window timeline from the two timestamp series."""
from datetime import datetime, timezone
from xml.etree import ElementTree as xml

from latency import HERE, read, windows

FIGURE = HERE / "validation-latency.svg"
INK, MUTED, BLUE, RUST = "#102d46", "#43586b", "#006998", "#a93814"


def render():
    points, events = windows(read("waves"), read("recovery"))
    start = points[0][0]
    attempt, error, _, restart, finish = events
    active = (attempt-start)/3600
    elapsed = (restart-attempt)/3600
    svg = xml.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 1000 510",
                      width="1000", height="510", role="img")
    xml.SubElement(svg, "title").text = "Elapsed time between releases of the wave simulation"
    xml.SubElement(svg, "desc").text = (
        f"Fifty windows took {active:.2f} hours. The interval between two attempts at "
        f"window 95 was {elapsed:.2f} hours. After recovery the next release took "
        f"{(finish-restart)/60:.1f} minutes.")
    xml.SubElement(svg, "rect", width="1000", height="510", fill="white")

    def label(x, y, value, size=16, colour=INK, anchor="start", bold=False):
        xml.SubElement(svg, "text", x=f"{x:.2f}", y=f"{y:.2f}", fill=colour, **{
            "font-family": "Arial, Helvetica, sans-serif", "text-anchor": anchor,
            "font-size": str(size), "font-weight": "bold" if bold else "normal"
        }).text = value

    def segment(x1, y1, x2, y2, colour, weight=1):
        xml.SubElement(svg, "line", x1=f"{x1:.2f}", y1=f"{y1:.2f}",
                       x2=f"{x2:.2f}", y2=f"{y2:.2f}", stroke=colour,
                       **{"stroke-width": str(weight)})

    def hours(t):
        return 64+876*(t-start)/(restart-start)

    label(30, 34, "a    Elapsed time from window 45 to the second release of window 95", 21, bold=True)
    split = hours(attempt)
    for left, right, colour, value in ((64, split, BLUE, active), (split, 940, RUST, elapsed)):
        segment(left, 91, right, 91, colour, 40)
        label((left+right)/2, 98, f"{value:.2f} h", 21, "white", "middle", True)
    label(64, 62, "Windows 45–94", colour=BLUE)
    label(split+14, 62, "Between attempts at window 95", colour=RUST)
    def utc(t):
        return datetime.fromtimestamp(t, timezone.utc).strftime("%d Dec %H:%M")

    for t, text, anchor in ((start, utc(start), "start"), (attempt, utc(attempt), "middle"),
                            (restart, utc(restart)+" UTC", "end")):
        segment(hours(t), 112, hours(t), 120, MUTED)
        label(hours(t), 140, text, 15, MUTED, anchor)
    segment(hours(error), 112, hours(error)+130, 153, RUST, 1.7)
    label(hours(error)+139, 159, f"Storage I/O error logged {utc(error)} UTC", 15, RUST)
    segment(30, 184, 970, 184, "#c8d6dd")
    label(30, 218, "b    Time to the next release for each completed window", 21, bold=True)
    label(64, 250, "Minutes", 16, MUTED)
    for value in (0, 10, 20, 30, 40, 50):
        y = 450-3.6*value
        label(51, y+5, str(value), 15, MUTED, "end")
        segment(62, y, 964, y, "#d4dee3")
    for j, (a, _, _, b) in enumerate(points):
        recovered = j == len(points)-1
        x = 891 if recovered else 71+j*15.4
        y = 450-3.6*(b-a)/60
        segment(x, 450, x, y, RUST if recovered else BLUE, 12 if recovered else 10)
        if recovered:
            label(x, y-13, f"{(b-a)/60:.1f} min", 16, RUST, "middle", True)
            label(x, 474, "95, retry", 16, RUST, "middle")
        elif j % 5 == 0 or j == 49:
            label(x, 474, str(j+45), 15, MUTED, "middle")
    label(444, 498, "Window number", 16, MUTED, "middle")
    return xml.tostring(svg, encoding="unicode")+"\n"


if __name__ == "__main__":
    FIGURE.write_text(render(), encoding="utf-8")
