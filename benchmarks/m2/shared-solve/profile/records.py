"""Strict wave log and nested reuse image readers. Does not launch anything."""
from collections import Counter
import hashlib
import math
import mmap
import struct

from capture import inputs, sha

END = 1 / math.sqrt(14) / 128
STEPS = range(3, 11)
MACRO = range(2, 12)
KINDS = {"point": "mpi_wait", "gather": "mpi_gather", "sum": "mpi_sum",
         "max": "mpi_max", "lengths": "mpi_lengths"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def add(table, key, item):
    require(key not in table, f"duplicate {key}")
    table[key] = item


def equal(values, field):
    first, *rest = values
    require(all(v == first for v in rest), f"mismatched {field}")
    return first


def image(data, n, binary):
    def word(b, offset):
        return struct.unpack_from("<Q", b, offset)[0]

    def unseal(b, tag):
        require(b[:16] == b"OPENMHD-RESTART\0" and word(b, 16) == 0x4D32433300000000 + tag
                and len(b) == word(b, 24) + 64
                and hashlib.sha256(b[:-32]).digest() == b[-32:], "invalid checkpoint seal")
        return b[32:-32]

    outer = unseal(data, 28)
    size = word(outer, 0)
    body = unseal(outer[8:8 + size], 27)
    history = outer[8 + size:]
    identity = " ".join(inputs(n).split()[:7]).encode() + struct.pack("<Q", 1)
    start = 112 + len(identity)
    require(struct.unpack_from("<3Q", body) == (0x4D32433300000005, 0x4D32433300000018, 0)
            and word(body, 24) == word(body, 64) == 32 and body[72:104].hex() == binary
            and word(body, 104) == len(identity) and body[112:start] == identity
            and word(body, start + 29 * 8) == n**3
            and struct.unpack_from("<d", body, start + 14 * 8)[0] == END
            and len(body) == start + 240 + 160 * n**3 + 40 and word(body, len(body) - 40) == 32
            and word(history, 0) == 4 and len(history) == 8 + 4 * 48 * n**3, "wrong reuse image")
    # Keep both envelope headers, fingerprint lengths, metadata, witness and history.
    h = hashlib.sha256()
    for part in (data[:72], body[:32], body[64:72], body[104:], history):
        h.update(part)
    return dict(whole=sha(data), science=h.hexdigest(), source=body[32:64].hex())


def checkpoint(path, n, binary):
    # Close on return, including malformed images whose traceback holds views.
    with path.open("rb") as stream:
        data = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
    return image(memoryview(data), n, binary)


def integer(token):
    require(token.isascii() and token.isdecimal(), f"bad unsigned integer {token}")
    return int(token)


def profile(lines, n, rank, size, seconds, iterations):
    times, calls, peaks, peers = {}, {}, {}, {}
    require(lines and lines[-1].split() == ["WP", "end", str(rank), str(size),
            sha("".join(lines[:-1]).encode())], "missing or corrupt rank trace")
    for line in lines[:-1]:
        _, kind, index, *fields = line.split()
        w = integer(index)
        require(w < 14, "unexpected profile window")
        if kind == "solve":
            value, = fields
            add(peaks, (w, "inclusive_solve_ns"), integer(value))
        elif kind == "time":
            stage, caller, ns, count = fields
            key = w, stage, caller
            add(times, key, integer(ns))
            calls[key] = integer(count)
            require((caller != "-") == (stage == "link" or stage.startswith("mpi_"))
                    and (stage == "other" or calls[key] > 0), "invalid stage")
        elif kind == "peak":
            name, value = fields
            add(peaks, (w, name), integer(value))
        elif kind == "peer":
            op, caller, remote, a, b, x, y = fields
            peer = integer(remote)
            require(op in KINDS and peer < size and peer != rank, "bad peer")
            row = tuple(map(integer, (a, b, x, y)))
            require(row[2] % 8 == row[3] % 8 == 0, "partial word")
            add(peers, (w, op, caller, peer), row)
        else:
            raise ValueError("unexpected record")
    for w in range(14):
        require((w, "other", "-") in times, f"missing window {w}")
        elapsed = sum(v for (i, _, _), v in times.items() if i == w)
        solve = peaks[w, "inclusive_solve_ns"]
        require(elapsed > 0 and times.get((w, "solve", "-"), 0) <= solve <= elapsed,
                "inconsistent inclusive solve")
    for w, stage in [(1, "diagnostics"), (12, "diagnostics"), (13, "checkpoint")]:
        require(calls.get((w, stage, "-")) == 1, f"missing {stage}")
    require(calls.get((13, "rank0_write", "-"), 0) == int(rank == 0)
            and peaks[13, "tmp.full.checkpoint"] > 352 * n**3
            and peaks[13, "tmp.full.checkpoint_records"] >= 160 * n**3
            and peaks[13, "tmp.full.parent_image"] > 160 * n**3
            and peaks[13, "tmp.full.reuse_payload"] > 352 * n**3, "checkpoint accounting")
    for w in STEPS:
        stages = {"cell_search", "cell_joining", "cell_faces", "sweeps", "curl_fits",
                  "curl_matrix", "face_flux", "projection_setup", "operator_product",
                  "scalar_products", "fourier", "solve", "inventory"}
        if size > 1:
            stages.update(["clip", "halo_pack", "halo_unpack", "transpose", "sums"])
            for op, caller in (("mpi_wait", "halo"), ("mpi_wait", "transpose"), ("mpi_gather", "sums")):
                require(calls.get((w, op, caller), 0) > 0, f"missing {op} for {caller}")
        for stage in stages:
            require(calls.get((w, stage, "-"), 0) > 0, f"missing step {w-2} {stage}")
        def count(name):
            return peaks[w, name]
        mesh = n**3 * (rank + 1) // size - n**3 * rank // size
        planes = n * (rank + 1) // size - n * rank // size
        require(count("mesh_resident") == n**3 and count("mesh_owned") == mesh
                and count("projection_owned") == planes * n**2
                and count("projection_ghosts") <= n**3 - planes * n**2
                and count("mesh_remote_with_faces") <= n**3 - mesh
                and count("nonzeros") > 0 and 0 < count("faces") <= count("faces_global")
                and count("full.state") >= n**3 * 72 and count("full.history") > 0
                and count("full.product_double") >= 24 * n**3
                and count("tmp.full.symbols") >= 96 * n**3
                and count("iterations") > 0, "bad work or storage count")
        endpoint = struct.unpack("<d", struct.pack("<Q", count("endpoint")))[0]
        require(endpoint == END * (w - 2) / 8, "wrong step endpoint")
    require(sum(peaks[w, "iterations"] for w in STEPS) == iterations, "step iteration sum")
    total = sum(v for (w, _, _), v in times.items() if w in MACRO)
    require(abs(total / 1e9 - seconds) <= 0.000501, "MACRO clock mismatch")
    expected = {(w, op, c, r) for (w, s, c) in calls for op, method in KINDS.items()
                if s == method for r in range(size) if r != rank}
    require(expected == peers.keys(), "missing or extra peer")
    for (w, op, caller, _), (sent, received, x, y) in peers.items():
        limit = calls[w, KINDS[op], caller]
        if op == "point":
            require(max(sent, received) <= limit and bool(x) == bool(sent)
                    and bool(y) == bool(received), "point count")
        else:
            require(sent == received == limit, "collective count")
    return times, peaks, peers, calls


def log(text, n, rank, size, instrumented):
    rows = {}
    wp, legacy = [], {}
    for line in text.splitlines(keepends=True):
        if line.startswith("WP "):
            wp.append(line)
            continue
        tokens = line.split()
        key = tokens[0]
        if key in ("TIME", "MEMORY"):
            start = 4 if key == "TIME" else 3
            require(tokens[1] == str(rank) and len(tokens) > start and math.isfinite(float(tokens[2]))
                    and float(tokens[2]) >= 0, "invalid legacy timer")
            add(legacy, (key, tuple(tokens[start:])), float(tokens[2]))
            continue
        add(rows, key + tokens[1] if key == "STATE" else key, tokens[1:])
    require(set(rows) == {"RANK", "LADDER", "START", "STATE0", "MACRO", "STATE1",
                          "BUDGET", "MEAN", "END"} and rows["END"] == ["1"]
            and rows["RANK"] == [str(rank), str(size)]
            and rows["LADDER"] == inputs(n).split(), "missing record or wrong case")
    for key, width in (("START", 2), ("STATE0", 14), ("STATE1", 14), ("MACRO", 11),
                       ("BUDGET", 2), ("MEAN", 2)):
        values = rows[key]
        require(len(values) == width and values[0] == str(int(key not in ("STATE0", "START")))
                and all(math.isfinite(float(x)) and float(x) >= 0 for x in values), f"bad {key}")
    macro = rows["MACRO"]
    iterations, seconds = integer(macro[4]), float(macro[6])
    require(float(rows["STATE0"][1]) == 0 and float(rows["STATE1"][1]) == float(macro[1]) == END
            and macro[2:4] == ["8", "0"] and iterations > 0 and seconds > 0
            and float(macro[7]) <= 1e-12 and float(macro[8]) <= 1e-9
            and min(map(float, macro[9:])) > 0 and float(rows["BUDGET"][1]) <= 1e-10,
            "incomplete or failed interval")
    require(bool(wp) == instrumented, "wrong instrumentation mode")
    trace = profile(wp, n, rank, size, seconds, iterations) if instrumented else None
    if instrumented and size > 1:
        solve = sum(trace[1][w, "inclusive_solve_ns"] for w in range(14)) / 1e9
        # The existing timer excludes the outer profiler entry, but charges
        # nested handlers. Keep the two values for the same scope comparable.
        old = legacy["TIME", ("solve",)]
        require(solve > 0 and old <= solve + 0.000501, "inconsistent legacy solve")
        trace[1][0, "legacy_solve_seconds"] = old
    science = [rows[k] for k in ("STATE0", "STATE1", "MEAN", "BUDGET")] + [macro[:5] + macro[7:]]
    return science, seconds, trace


def balance(traces):
    for rank, (_, _, peers, _) in enumerate(traces):
        for (w, op, caller, remote), (a, b, x, y) in peers.items():
            reverse = traces[remote][2].get((w, op, caller, rank))
            require(reverse == (b, a, y, x), "unbalanced communication")
    for w in STEPS:
        for key in ("iterations", "faces_global"):
            equal([m[w, key] for _, m, _, _ in traces], key)


def breakdown(traces, windows):
    ranks = []
    for times, _, _, _ in traces:
        elapsed = Counter()
        for (w, stage, caller), value in times.items():
            if w in windows:
                elapsed[stage if caller == "-" else stage + "/" + caller] += value
        ranks.append(elapsed)
    return ranks
