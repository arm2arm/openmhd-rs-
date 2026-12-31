"""Read the four measured C3part01 files independently of the Rust loader."""
from hashlib import sha256
from struct import pack, unpack_from

from case import require


def inspect(case, data, run):
    mixed = case.startswith("mixed-")
    ranks = int(case[-1])
    step = max(run["BOX"])
    box, total = run["BOX"][step], run["TOTAL"][step]
    key = sha256(data[:2016]).digest()
    require(data[:8] == b"C3part01" and key == data[2016:2048], case + " header")
    require(unpack_from("<2d", data, 8) == ((2.5e-9, 8.) if mixed else (0., 0.)),
            case + " next clock")
    cursor = 24
    if mixed:
        require(unpack_from("<8s2dQ", data, cursor) == (b"C3k08v01", 0.0101, 245., 4095),
                case + " sink settings")
        cursor += 32
    # G3 magic, thirteen physical and accuracy fields, mesh and gas
    # controls, then the 32-byte random key.
    require(data[cursor:cursor+8] == b"C3star01" and data[cursor+128:cursor+160] == bytes([17])*32,
            case + " stellar key")
    cursor += 160
    count = box["stars"]
    require(unpack_from("<4Q", data, cursor) == (ranks, 4096, 4096, count), case + " counts")
    cursor += 32
    require(unpack_from("<2d", data, cursor) == (box["a"], total["start"]), case + " epoch")
    cursor += 11 * 8
    require(unpack_from("<3Q", data, cursor) == (1, step, total["repeated"]), case + " counters")
    cursor += 24
    for report in (box, total):
        order = [0, 2, 3, 1, *range(4, 14), 16, 17, 18]
        require(list(unpack_from("<17d", data, cursor)) == [report["budget"][j] for j in order],
                case + " G3 budget")
        cursor += 17 * 8
    if mixed:
        hole = run["HOLE"][step]
        state = hole["state"]
        values = state[3:9] + state[:3] + hole["sample"] + hole["last"] + hole["total"]
        require(unpack_from("<Q25d", data, cursor) == (1, *values), case + " sink and transfers")
        cursor += 26 * 8
    require(not any(data[cursor:2016]), case + " padding")

    sums = {t: [0]*4 for t in (b"gas", b"dark", b"star", b"id", b"volume")}

    def add(tag, name, values):
        row = pack("<Q", name) + pack(f"<{len(values)}d", *values)
        words = unpack_from("<4Q", sha256(tag + row).digest())
        for j, value in enumerate(words):
            sums[tag][j] = (sums[tag][j] + value) % (1 << 64)

    cursor = 2048
    pages = 0

    def rows(ids, width):
        nonlocal cursor, pages
        for start in range(0, len(ids), 256):
            chunk = ids[start:start+256]
            end = cursor + len(chunk)*width
            digest = sha256(key + pack("<Q", cursor) + data[cursor:end]).digest()
            require(digest == data[end:end+32], f"{case} checksum at {cursor}")
            for j, index in enumerate(chunk):
                yield index, cursor + j*width
            cursor = end + 32
            pages += 1

    # Scan in file order, deriving the writer extents directly from the
    # gas blocks, contiguous dark slices and round-robin stellar IDs.
    for r in range(ranks):
        gas = range((4*r // ranks)*1024, (4*(r+1) // ranks)*1024)
        for i, at in rows(gas, 112):
            q = unpack_from("<14d", data, at)
            add(b"gas", i, q[:6] + q[7:])
            add(b"volume", i, q[6:7])
    for r in range(ranks):
        dark = range(4096*r // ranks, 4096*(r+1) // ranks)
        for i, at in rows(dark, 56):
            add(b"dark", 4096+i, unpack_from("<7d", data, at))
    for r in range(ranks):
        for i, at in rows(range(r, count, ranks), 112):
            name, parent, birth, *values = unpack_from("<3Q11d", data, at)
            require(name == 8192+i and parent < 4096 and 1 <= birth <= step, case + " star identity")
            add(b"id", name, [parent, birth, *values[:2]])
            add(b"star", name, [parent, birth, *values])
    require(cursor == len(data), case + " trailing data")
    hashes = ["".join(f"{word:016x}" for word in group) for group in sums.values()]
    require(hashes == box["hash"][:4] + [total["volumes"]], case + " checkpoint fingerprints")
    return pages
