"""Independent, read-only decoding for the quarter-box 3D PM experiment."""
import hashlib
import math
import struct

from verify_density import entity
from verify_owners import require
from live_initial import initial


class Reader:
    def __init__(self, data, version=None):
        self.data = memoryview(data)
        self.at = 0
        if version is not None:
            magic, actual, size = self.take("16sQQ")
            require(magic == b"OPENMHD-RESTART\0" and version == actual
                    and size + 64 == len(data), "native format")
            require(hashlib.sha256(data[:-32]).digest() == data[-32:], "native checksum")
            self.data = self.data[:-32]

    def take(self, fmt):
        n = struct.calcsize("<" + fmt)
        require(self.at + n <= len(self.data), "short field")
        result = struct.unpack_from("<" + fmt, self.data, self.at)
        self.at += n
        return result

    def section(self):
        n, = self.take("Q")
        require(n <= len(self.data) - self.at, "short section")
        self.at += n
        return self.data[self.at-n:self.at]

    def finish(self):
        require(self.at == len(self.data), "trailing checkpoint data")


def gas_state(data, stop, executable):
    """Check ID allocator, cap hierarchy, both species and mechanical energy."""
    adaptive = Reader(data, 0x4D34414400000001)
    allocator = Reader(adaptive.section())
    namespace, next_id, seed, epoch = allocator.take("4Q")
    allocator.finish()
    require((namespace, seed, epoch) == (77, 1326, stop) and next_id <= stop, "allocator")
    moving = Reader(adaptive.section(), 0x4D344D5600000001)
    adaptive.finish()
    gas = Reader(moving.section(), 0x4D32433300000001)
    require(len(gas.section()) == 32 and gas.section().hex() == executable, "executable")
    dm = Reader(gas.section())
    require(dm.section() == b"joint-pm-v2" and dm.take("QQ") == (stop, 64), "DM epoch")
    energy = []
    momentum = [[], [], []]
    for i in range(64):
        namespace, counter, m, *x = dm.take("QQ7d")
        require((namespace, counter, m) == (98, i, 4/64)
                and all(0 <= v < 1 for v in x[:3]) and all(map(math.isfinite, x)), "DM state")
        energy.append(0.5*m*sum(v*v for v in x[3:]))
        for row, v in zip(momentum, x[3:]):
            row.append(m*v)
    require(dm.take("B") == (0,), "DM assignment")
    dm.finish()

    require(gas.take("15d") == (0., 0., 0., 1., 1., 1., 5/3, .125, -.0625, .25,
                                 0., 0., 0., 1., stop*2**-20), "gas model or time")
    origin = gas.take("3d3q3d")
    require(all(map(math.isfinite, origin)), "gas origin")
    # This reference includes every applied gas kick. Check gas alone
    # against it, then check the joint momentum against t=0 independently.
    expected_gas = gas.take("5d")
    count, = gas.take("Q")
    require(64-stop <= count <= 64+stop, "gas population")
    sites, masses = {}, []
    for _ in range(count):
        identifier = entity(*gas.take("QQ"))
        cell = gas.take("3d3q3d5d4d")
        require(all(map(math.isfinite, cell)) and all(0 <= x < 1 for x in cell[:3])
                and cell[9] > 0, "gas state")
        sites[identifier] = (cell[:3], cell[3:6])
        masses.append(cell[9])
        for row, q in zip(momentum, cell[10:13]):
            row.append(q)
        energy.append(cell[13])
    require(len(sites) == count and len(gas.section()) == 32, "gas IDs or witness")
    gas.finish()
    require(moving.take("ddQQQBd") == (2**-16, 2**-22, 100000, 1, 1, 1, .1),
            "Lloyd controls")
    caps = moving.take(f"{count}d")
    require(set(caps) == {2**-22, 2**-23} and moving.take("B") == (0,), "gas caps or sync")
    moving.finish()
    gas_totals = [math.fsum(masses), *(math.fsum(col[64:]) for col in momentum),
                  math.fsum(energy[64:])]
    require(max(abs(x-y) for x, y in zip(gas_totals, expected_gas)) < 1e-10, "gas budget")
    joint = [math.fsum(masses), *map(math.fsum, momentum)]
    defect = max(abs(x-y) for x, y in zip(joint, initial()[:4]))
    require(defect < 1e-10, "joint conservation")
    return sites, next_id, math.fsum(energy), caps.count(2**-23), defect, joint


def inspect_state(data, grid, wrapped, fine, blocks, executable, *, band=None, include_joint=False):
    """Read each native envelope. A zero grid denotes uncorrected volume CIC."""
    stop = len(blocks)
    if band is not None:
        limit, paired = band
        require(wrapped and 0 < 2*limit < grid and type(paired) is bool,
                "finite band required")
    if wrapped:
        outer = Reader(data, 1)
        if band is None:
            require(outer.section() == b"quarter-volume-cic-v1", "assignment")
        else:
            require(outer.section() == b"quarter-band-cic-v1"
                    and outer.take("QB") == (limit, int(paired)), "particle sampling")
        require(outer.take("QdB") == (grid or 8, 1., int(bool(grid))), "assignment")
        data = outer.section()
    state = Reader(data, 1)
    require(state.section() == b"adaptive-volume-density-v1"
            and state.take("BQ") == (int(fine), stop), "gravity clock")
    sites, next_id, mechanical, fast, defect, joint = gas_state(state.section(), stop, executable)
    state.finish()
    require(abs(mechanical-blocks[-1]["mechanical"][2]) <= 1e-12, "native mechanical energy")
    active = {entity(40, i) for i in range(64)}
    splits = 0
    last_edit = None
    for i, block in enumerate(blocks):
        if block["action"] != "Keep":
            last_edit = i
        if block["action"] == "Merge":
            active.remove(block["site"])
        elif block["action"] == "Split":
            active.add(block["site"])
            splits += 1
    require(set(sites) == active and next_id == splits, "native gas census")
    require(abs(blocks[0]["mechanical"][0]-initial()[4]) <= 1e-12, "initial gas energy")
    result = dict(fast=fast, cells=len(sites), mechanical=mechanical, joint_defect=defect)
    if include_joint:
        result["joint"] = joint
    if grid:
        require(wrapped and outer.take("Q") == (last_edit,), "fit epoch")
        b = outer.take(f"{grid**3}d")
        require(max(b) == 1 and all(0 < x <= 1 for x in b) and min(b) < 1, "PM factors")
        wrapped_anchors = 0
        for identifier, (position, winding) in sites.items():
            require(entity(*outer.take("QQ")) == identifier, "anchor order")
            center = outer.take("3d")
            image = outer.take("3q")
            # A child can be born across a periodic seam. Check the original
            # lift against the stored gas generator, including both windings.
            require(all(-.5 <= x <= 1.5 for x in center), "anchor position")
            require(all(abs((x-y)+(i-j)) < .5
                        for x, y, i, j in zip(center, position, image, winding)), "anchor lift")
            wrapped_anchors += int(any(image))
        result.update(last_edit=last_edit, min_factor=min(b), wrapped_anchors=wrapped_anchors)
    if wrapped:
        outer.finish()
    return result
