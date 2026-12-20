"""Magnetic rows imported at the ends of the archived moving-mesh windows."""
import argparse
from typing import NamedTuple

from rounds import HERE, halo, replay, require, sha

TICKS = (2, 3, 6, 7, 10, 11, 14)
LABELS = ("AVECTOR", "CLEANING", "FIELDCUT")
FIGURE = HERE / "magnetic-rows.svg"


class Delivery(NamedTuple):
    owned: int
    incoming: tuple[int, ...]
    outgoing: tuple[int, ...]
    # Incremental requests, in the order used to build the sample set.
    gas: int
    review: int
    writer: int


def deliveries(ranks, n, size):
    """Count each remote row at its receiver, separating the three fields."""
    require(len(ranks) == size, "rank count")
    result = []
    for r, record in enumerate(ranks):
        history = {}
        for tag in (*LABELS, "INPUTS", "CLOSEFIELD", "CLOSEGAS"):
            ticks = TICKS[::2] if tag.startswith("CLOSE") else TICKS
            rows = halo.lines(record, tag)
            require(len(rows) == len(ticks), "exchange coverage")
            for t, row in zip(ticks, rows, strict=True):
                require(row[1:3] == [str(r), str(t)], "rank or tick")
                history[t, tag] = tuple(map(int, row[3:]))
        values = []
        for t in TICKS:
            cells, own, gas, vector, scalar, slopes, donors = history[t, "INPUTS"]
            require(cells == n**3 and 0 <= own <= gas <= scalar <= vector <= cells and
                    own <= donors <= slopes <= vector, "sample sets")
            union = field = gas
            if t in TICKS[::2]:
                total, local, halo_size, review, union, saved = history[t, "CLOSEGAS"]
                require((total,local,halo_size,saved) == (cells,own,gas,own) and
                        review*size == cells and max(gas,review) <= union <= min(cells,gas+review),
                        "gas ownership")
                field = cells if r == 0 else union
                require(history[t, "CLOSEFIELD"] == (cells,own,field,cells if r == 0 else own,own),
                        "writer coverage")
            incoming, outgoing = [], []
            for label, count in zip(LABELS, (vector, scalar, field), strict=True):
                total, local, kept, received, sent = history[t, label]
                require((total,local,kept) == (cells,own,own) and kept + received == count and
                        0 <= sent <= (size-1)*own, "local or imported rows")
                incoming.append(received)
                outgoing.append(sent)
            increments = (gas - own, union - gas, field - union)
            require(min(increments) >= 0 and sum(increments) == incoming[2], "field requests")
            values.append(Delivery(own, tuple(incoming), tuple(outgoing), *increments))
        result.append(values)
    for tick in zip(*result, strict=True):
        require(sum(row.owned for row in tick) == n**3, "global ownership")
        for i in range(len(LABELS)):
            require(sum(row.incoming[i] for row in tick) ==
                    sum(row.outgoing[i] for row in tick), "peer totals")
    return result


def paired(cases):
    for n, size, suffix in ((4,4,"4"), (8,4,"8"), (8,8,"8r8")):
        control, run = [deliveries(cases[mode+suffix]["ranks"], n, size)
                        for mode in ("control", "restart")]
        require(control == run, "trajectory search changed the magnetic requests")
        yield n, size, len(TICKS)*n**3*(size-1), [row for rank in run for row in rank]


def summarize(cases):
    for n, size, total, rows in paired(cases):
        yield n, size, total, tuple(sum(r.incoming[k] for r in rows) for k in range(len(LABELS)))


def requests(cases):
    """Incremental physical-field deliveries. Count overlapping requests once."""
    for n, size, total, rows in paired(cases):
        yield (n, size, sum(r.gas for r in rows), sum(r.review for r in rows),
               sum(r.writer for r in rows), sum(r.incoming[2] for r in rows), total)


def field_table(results):
    yield "| Cells | MPI × workers | Gas stencil | Extra review | Extra writer | Total received | Full exchange |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: |"
    for n, size, *counts in results:
        shown = " | ".join(f"{count:,}" for count in counts)
        yield f"| {n}³ | {size} × {8//size} | {shown} |"


def field_finding(row):
    n, size, gas, review, writer, received, _ = row
    return (f"On {size} ranks at {n}³, the gas stencil accounted for {gas:,} of "
            f"{received:,} remote magnetic-field rows ({100*gas/received:.2f}%). "
            f"The ordered review added {review:,} rows and the writer added "
            f"{writer:,} ({100*writer/received:.2f}% of the total).")


def archive():
    path = halo.DATA / "mpich.zip"
    require(sha(path.read_bytes()) == halo.ARCHIVE, "trajectory archive")
    return replay.load(path, "reana.json")


def table(results):
    yield "| Cells | MPI × workers | Full exchange per channel | Vector potential | Cleaning scalar | Magnetic field |"
    yield "| --- | --- | ---: | ---: | ---: | ---: |"
    for n, size, total, counts in results:
        shown = " | ".join(f"{count:,} ({100*count/total:.2f}%)" for count in counts)
        yield f"| {n}³ | {size} × {8//size} | {total:,} | {shown} |"


def plot(results):
    """Horizontal scale starts at zero and measures rows omitted by sparse exchange."""
    rows = ['<svg xmlns="http://www.w3.org/2000/svg" width="920" height="486" viewBox="0 0 920 486" role="img" aria-labelledby="title description">',
            '<title id="title">Remote rows avoided at moving window boundaries</title>',
            '<desc id="description">Fractions omitted relative to a full exchange. The largest saving is for the magnetic field on eight ranks. Vector potential imports remain close to the full exchange in all three runs.</desc>',
            '<rect width="920" height="486" rx="8" fill="#ffffff"/>',
            '<g font-family="DejaVu Sans, sans-serif" fill="#172f47">']
    def text(x, y, value, size=14, anchor="start", bold=400):
        rows.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{bold}">{value}</text>')
    text(24, 35, "Remote rows avoided at moving window boundaries", 22, bold=700)
    text(24, 62, "Four closes and three reopenings per layout. Each channel has its own full exchange.", 15)
    text(24, 97, "Cells  /  MPI × workers", 13, bold=700)
    text(887, 97, "Avoided", 13, "end", 700)
    for percent in range(0,21,5):
        x = 373+21*percent
        text(x, 97, f"{percent}%", 13, "middle")
        rows.append(f'<path d="M{x} 107V438" stroke="#d7e1ea"/>')
    for b,(n,size,total,counts) in enumerate(results):
        y = 138+110*b
        text(24, y+15, f"{n}³   /   {size} × {8//size}", 17, bold=700)
        text(24, y+39, f"{total:,} possible", 13)
        for k, (label, color, received) in enumerate(zip(
                ("Vector potential", "Cleaning scalar", "Magnetic field"),
                ("#584898","#00786e","#b85020"), counts, strict=True)):
            cy = y+27*k
            saved = 100*(total-received)/total
            width = 21*saved
            text(192, cy+5, label)
            rows.append(f'<rect x="373" y="{cy-6}" height="12" width="{width:.3f}" fill="{color}"/>')
            rows.append(f'<circle cx="{373+width:.3f}" cy="{cy}" r="3" fill="{color}"/>')
            text(887,cy+5,f"{saved:.2f}%",15,"end",700)
        if b < 2:
            rows.append(f'<path d="M24 {y+82}H894" stroke="#e1e9ee"/>')
    text(24,465,"Source  ·  OpenMHD-RS 7ddb26ba78, periodic Lloyd shear. Counts exclude locally owned rows.",13)
    return "\n".join([*rows, "</g>", "</svg>", ""])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-figure", action="store_true")
    args = parser.parse_args()
    doc, _ = archive()
    data = list(summarize(doc["cases"]))
    if args.write_figure:
        FIGURE.write_text(plot(data), encoding="utf-8")
    print(*table(data), sep="\n")
    counts = list(requests(doc["cases"]))
    print(*field_table(counts), sep="\n")
    print(field_finding(counts[-1]))
