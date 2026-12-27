"""Replay the frozen full-crossing reader across CPython hypot implementations."""
import math

import full


def reference16(rect, runs, report, motion):
    """Check all N16 data and decisions, isolating rounding of the 3-vector norm."""
    job = runs[motion]
    path = full.TUBE/"crossing"/(motion+".txt.gz")
    with rect.packet(path.read_bytes(), job) as stream:
        measured, _, _ = rect.COARSE.read_case(stream, motion, crossing=True)
    # full.review pins both N16 archive hashes and the exact summary before calling us.
    # The unmodified reader has already decided every physical check from native data.
    previous = report["cases"][motion]
    actual = dict(measured, sha256=job["archived_sha256"])
    full.require({k: v for k, v in actual.items() if k != "history"} ==
                 {k: v for k, v in previous.items() if k != "history"}
                 and len(actual["history"]) == len(previous["history"]) == 17, "N16 archive or verdict")
    for new, old in zip(actual["history"], previous["history"]):
        a, b = new["mean_over_scale"], old["mean_over_scale"]
        full.require(dict(new, mean_over_scale=b) == old and math.isfinite(a) and math.isfinite(b)
                     and abs(a-b) <= 2*math.ulp(b) and (a <= 1e-9) == (b <= 1e-9),
                     f"{motion} N16 frame {old['step']}")
    return measured


if __name__ == "__main__":
    # Keep the byte-pinned 23-control reader unchanged. Only this process uses
    # the cross-version N16 comparison. Use the actual recomputation in all deltas.
    full.reference16 = reference16
    raise SystemExit(full.main())
