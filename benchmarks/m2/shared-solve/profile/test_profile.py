"""Synthetic reducer guards for the authorized preflight. No wave required."""
import hashlib
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from capture import inputs, sha
from records import END, STEPS, balance, image, log, profile
from reduce import contents, overhead, stage_table


def packed(*values):
    return struct.pack("<" + "Q" * len(values), *values)


def seal(tag, data):
    raw = b"OPENMHD-RESTART\0" + packed(0x4D32433300000000 + tag, len(data)) + data
    return raw + hashlib.sha256(raw).digest()


def native(mark, history=0):
    cells = 16**3
    label = " ".join(inputs(16).split()[:7]).encode() + packed(1)
    fingerprint = packed(32) + bytes([mark]) * 32
    body = packed(0x4D32433300000005, 0x4D32433300000018, 0) + fingerprint * 2
    body += packed(len(label)) + label + bytes(14 * 8) + struct.pack("<d", END)
    body += bytes(14 * 8) + packed(cells) + bytes(160 * cells) + packed(32) + bytes(32)
    parent = seal(27, body)
    return seal(28, packed(len(parent)) + parent + packed(4) + bytes([history]) * (192 * cells))


def rows():
    rows = []
    for w in range(14):
        rows.extend([f"WP solve {w} {int(w in STEPS)}", f"WP time {w} other - 100000000 0"])
    for w in (1, 12):
        rows.append(f"WP time {w} diagnostics - 1 1")
    rows.extend(["WP time 13 checkpoint - 1 1", "WP time 13 rank0_write - 1 1"])
    for key in ("checkpoint", "checkpoint_records", "parent_image", "reuse_payload"):
        rows.append(f"WP peak 13 tmp.full.{key} 2000000")
    for w in STEPS:
        for stage in ("cell_search cell_joining cell_faces sweeps curl_fits curl_matrix face_flux "
                      "projection_setup operator_product scalar_products fourier solve inventory").split():
            rows.append(f"WP time {w} {stage} - 1 1")
        endpoint, = struct.unpack("<Q", struct.pack("<d", END * (w - 2) / 8))
        metrics = dict(mesh_resident=4096, mesh_owned=4096, projection_owned=4096, projection_ghosts=0,
                       mesh_remote_with_faces=0, nonzeros=10000, faces=30000, faces_global=30000,
                       iterations=100, endpoint=endpoint)
        for key in ("full.state", "full.history", "full.product_double", "tmp.full.symbols"):
            metrics[key] = 1000000
        rows.extend(f"WP peak {w} {k} {v}" for k, v in metrics.items())
    return rows


def trace(values):
    lines = [row + "\n" for row in values]
    lines.append("WP end 0 1 " + sha("".join(lines).encode()) + "\n")
    return profile(lines, 16, 0, 1, 1., 800)


class Profile(unittest.TestCase):
    def test_science_and_completion(self):
        state = "100 " + "1 " * 11
        text = (f"RANK 0 1\nLADDER {inputs(16)}\nSTART 0 1\nSTATE 0 0 {state}\n"
                f"MACRO 1 {END} 8 0 800 0 1 0 0 1 1\nSTATE 1 {END} {state}\n"
                "BUDGET 1 0\nMEAN 1 0\nEND 1\n")
        log(text, 16, 0, 1, False)
        for damaged in (text.replace("reuse", "lattice"), text.replace("8 0 800", "7 0 800"),
                        text.replace("BUDGET 1 0", "BUDGET 1 nan"), text + "END 1\n", text[:-6]):
            with self.assertRaises(ValueError):
                log(damaged, 16, 0, 1, False)

    def test_removed_or_duplicate_observations_even_after_resealing(self):
        records = rows()
        trace(records)
        for damaged in (records[2:], records + [records[-1]],
                        [r for r in records if " 4 " not in r],
                        [r for r in records if "endpoint" not in r],
                        [r.replace("iterations 100", "iterations 200") for r in records]):
            with self.assertRaises((ValueError, KeyError)):
                trace(damaged)

    def test_full_and_normalized_images(self):
        def read(k, history=0):
            return image(memoryview(native(k, history)), 16, (bytes([k]) * 32).hex())
        self.assertNotEqual(read(1)["whole"], read(2)["whole"])
        self.assertEqual(read(1)["science"], read(2)["science"])
        self.assertNotEqual(read(1)["science"], read(1, 1)["science"])
        raw = bytearray(native(1))
        raw[300] ^= 1
        for bad in (raw, seal(28, raw[32:-32])):
            with self.assertRaises(ValueError):
                image(memoryview(bad), 16, "01" * 32)

    def test_missing_rank_and_asymmetric_bytes(self):
        with TemporaryDirectory() as d, self.assertRaises(ValueError):
            contents(Path(d), ["0.log"])
        with self.assertRaises(ValueError):
            balance([({}, {}, {(3, "point", "halo", 1): (1, 0, 8, 0)}, {}),
                     ({}, {}, {}, {})])

    def test_different_stage_maxima_are_not_additive(self):
        def sample(a, b):
            return {(3, "a", "-"): a, (3, "b", "-"): b}, {(3, "inclusive_solve_ns"): 1}, {}, {}
        data = stage_table([sample(1, 8), sample(6, 2)], [3])
        self.assertEqual(data["total"]["maximum"], 9e-9)
        self.assertEqual(data["seconds"]["a"]["on_slowest"], 1e-9)
        pairs = [{"A": {"wall": a}, "B": {"wall": b}} for a, b in ((5, 6), (7, 7), (6, 5))]
        self.assertEqual(overhead(pairs, "wall")["noise_seconds"], 2)


if __name__ == "__main__":
    unittest.main()
