"""Rebuild M3 operator setup tables from the checked rank transcripts."""
from close_archive import PAIRS, rows
from setup_rows import audit


def statistics(doc):
    records = doc["ranks"]
    storage = [list(map(int, row[2:])) for record in records
               for row in rows(record, "diagnostics", "FITSETUP")]
    sides = sum(n for t, _, n, *_ in storage if t == 4)
    memory = sum(slots * width + degree for t, _, _, slots, width, _, degree, *_ in storage if t == 4)
    largest = max(slots * width + degree for _, _, _, slots, width, _, degree, *_ in storage)
    costs = [rows(r, "diagnostics", "COST")[0] for r in records]
    return (sides, memory, largest, sum(int(c[-1]) for c in costs),
            doc["seconds"], max(int(c[-3]) for c in costs) / 1024)


def tables(archive):
    storage, runtime = [], []
    for side, ranks, workers in PAIRS:
        spec = f"-n{side}-r{ranks}-t{workers}"
        old, new = (archive["cases"][name + spec] for name in ("prior", "trial"))
        audit(old, new)
        a, b, c, traffic, t1, p1 = statistics(old)
        x, y, z, _, t2, p2 = statistics(new)
        prefix = f"| {side}³ | {ranks} × {workers} |"
        storage.append(f"{prefix} {a:,} | {x:,} | {b:,} | {y:,} | {c:,} | {z:,} |")
        runtime.append(f"{prefix} {traffic:,} | {t1:.2f} | {t2:.2f} | {p1:.2f} | {p2:.2f} |")
    return [storage, runtime]


if __name__ == "__main__":
    from test_close_setup import SparseSetup

    for group in tables(SparseSetup.current.load()):
        print(*group, "", sep="\n")
