"""Rebuild M3 cell incidence tables from the checked rank transcripts."""
from close_archive import PAIRS, rows
from incidence_rows import audit


def statistics(doc):
    records = doc["ranks"]
    storage = [list(map(int, row[2:])) for record in records
               for row in rows(record, "diagnostics", "INCIDENCES")]
    memory = sum(slots * width for t, _, _, slots, width in storage if t == 4)
    costs = [rows(r, "diagnostics", "COST")[0] for r in records]
    return (memory, sum(int(c[-1]) for c in costs), doc["seconds"],
            max(int(c[-3]) for c in costs) / 1024)


def tables(archive):
    storage, geometry, runtime = [], [], []
    for side, ranks, workers in PAIRS:
        spec = f"-n{side}-r{ranks}-t{workers}"
        old, new = (archive["cases"][name + spec] for name in ("prior", "trial"))
        audit(old, new)
        m1, c1, t1, p1 = statistics(old)
        m2, c2, t2, p2 = statistics(new)
        prefix = f"| {side}³ | {ranks} × {workers} |"
        storage.append(f"{prefix} {m1:,} | {m2:,} | {c1:,} | {c2:,} | +{100*(c2/c1-1):.2f}% |")
        runtime.append(f"{prefix} {t1:.2f} | {t2:.2f} | {p1:.2f} | {p2:.2f} |")
    for _, doc in sorted(archive["geometry"].items()):
        case = doc["case"]
        prefix = f"| {case['side']}³ | {case['ranks']} × {case['workers']} |"
        summaries = [next(line.split() for line in log if line.startswith("INCIDENCES "))
                     for log in doc["ranks"]]
        active = sum(int(s[2]) > 0 for s in summaries)
        sides = [int(s[3]) for s in summaries]
        faces = int(doc["ranks"][0][-1].split()[7])
        other = sum(int(s[-1]) for s in summaries)
        geometry.append(f"{prefix} {active} | {faces:,} | {sum(sides):,} | {max(sides):,} | {other:,} |")
    return [storage, geometry, runtime]


if __name__ == "__main__":
    from test_close_incidences import OwnerIncidences

    for group in tables(OwnerIncidences.current.load()):
        print(*group, "", sep="\n")
