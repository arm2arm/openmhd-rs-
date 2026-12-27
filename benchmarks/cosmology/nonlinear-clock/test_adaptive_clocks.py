"""Synthetic compact-clock controls. No campaign files are required."""

import gzip
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import tempfile
import unittest

import adaptive_clocks as c
import adaptive_run as a


class AdaptiveClocks(unittest.TestCase):
    def test_epoch_accounting(self):
        text = "\n".join([a.CLOCK, "1,1,2,0,4,5,1,2",
                          "2,2,8,0,2,6,2,1", "2,2,8,1,2,7,2,1",
                          "3,8,9,0,0,0,4,1", "3,8,9,1,0,0,4,1", "3,8,9,2,4,8,4,1"])
        x, y = c.intervals(text, [0, 2, 3], 4)
        self.assertEqual(x["pm_evaluations"], 3)
        self.assertEqual(x["first_mixed"], dict(step=2, scale_start=2., scale_end=8.))
        self.assertEqual(x["particle_steps_per_bin"][:2], [6, 2])
        self.assertEqual(x["last_interval_particles_per_bin"][:2], [2, 2])
        self.assertAlmostEqual(x["particle_log_a_fraction_per_bin"][1], 1/3)
        self.assertEqual(x["total_pair_kicks"], 18)
        self.assertEqual(y["finest_intervals"], 4)
        self.assertEqual(y["highest_bin"], 2)
        self.assertIsNone(y["first_mixed"])
        for ends in ([0, 2], [0, 4]):
            with self.assertRaises(ValueError):
                c.intervals(text, ends, 4)

    def test_native_bindings(self):
        cap = a.CASES["coarse"][1]
        counts = [0, *a.expected_counts(cap, False)]
        files = {f: sha256(f.encode()).hexdigest() for f in c.NATIVE}
        files["particles-0000.csv"] = a.INITIAL
        row = dict(case="coarse", command=a.arguments("coarse"), initial=a.SOURCE, binary=a.SOLVER,
                   packet="b"*64, early=False, files=files, steps=counts, epochs=c.EPOCHS,
                   momentum_error=[0., 1e-14, 2e-14, 3e-14], clock={})

        def parse(record, key="coarse"):
            raw = (json.dumps(record, sort_keys=True) + "\n").encode()
            return c.progress(raw, key, sha256(raw).hexdigest())

        index = ["snapshot,scale_factor,redshift,step"]
        for i, (scale, n) in enumerate(zip(c.EPOCHS, counts)):
            index.append(f"{i},{scale},{1/scale-1},{n}")
        lines, start = [a.CLOCK], a.START
        for first, stop, target in zip(counts, counts[1:], a.EPOCHS):
            for j in range(first+1, stop+1):
                end = target if j == stop else start*math.exp(cap)
                lines.append(f"{j},{start},{end},0,{a.SIZE-1},1,2,{2 if j == 1 else 1}")
                lines.append(f"{j},{start},{end},1,1,2,2,{2 if j == 1 else 1}")
                start = end
        text = "\n".join(lines)
        row["clock"] = a.audit_clock(io.StringIO(text), cap, False)
        data = {"snapshots.csv": "\n".join(index), "block_timesteps.csv": text,
                "configuration.txt": """model=flat-lambda-cdm-gaussian-split-tsc-v1
timestep=gaussian-split-adaptive-block-v1
softening_comoving=0.01
box_length=100
mesh_side=512
particles=262144
omega_m=0.308
hubble_today=100
g=43.0187083681447
max_log_step=0.0025
acceleration_step_eta=0.0025
maximum_bin=12
"""}
        report = c.replay("coarse", parse(row), data)
        self.assertEqual([e["steps"] for e in report["intervals"]], [1248, 208, 208])
        self.assertEqual(report["clock"]["total_pair_kicks"], counts[-1]*3)
        for changes in (dict(early=True), dict(steps=counts[:-1]), dict(packet="bad"),
                        dict(command=a.arguments("fine")), dict(files={}),
                        dict(momentum_error=[0.]*3), dict(momentum_error=[0., 0., 0., 1e-10])):
            with self.assertRaises(ValueError):
                parse(dict(row, **changes))
        with self.assertRaises(ValueError):
            parse(row, "local")
        with self.assertRaises(ValueError):
            c.replay("coarse", dict(row, clock={}), data)
        for bad in (index[:-1], index+[index[-1]], [*index[:-1], "3,1,0,1663"]):
            with self.assertRaises(ValueError):
                c.replay("coarse", row, {**data, "snapshots.csv": "\n".join(bad)})

    def test_compact_hashes(self):
        files = {name: sha256(name.encode()).hexdigest() for name in c.COMPACT}
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name in c.COMPACT:
                (d/(name+".gz")).write_bytes(gzip.compress(name.encode()))
            self.assertEqual(c.read_native(d, files), {k: k for k in c.COMPACT})
            for name in c.COMPACT:
                with self.assertRaises(ValueError):
                    c.read_native(d, {**files, name: "0"*64})

    def test_release_identity(self):
        job = dict(name="om26-adpf26-coarse.1", args=["python3", "-B", "adaptive_run.py", "coarse"],
                   cpu=8, threads=8, memory="20Gi", command_sha256="b"*64, inputs={"solver": a.SOLVER})
        saved = dict(job, start="a", end="b", resources=["1"], output_sha256="a"*64)
        full = dict(saved, return_code=0)
        self.assertEqual(c.identity("coarse", job, saved), saved["output_sha256"])
        self.assertEqual(c.identity("coarse", job, saved, full), saved["output_sha256"])
        for change in (dict(name="wrong"), dict(command_sha256="f"*64), dict(inputs={}), dict(cpu=1)):
            with self.assertRaises(ValueError):
                c.identity("coarse", job, dict(saved, **change))
        with self.assertRaises(ValueError):
            c.identity("coarse", job, saved, dict(full, output_sha256="c"*64))
        with self.assertRaises(ValueError):
            c.progress(b"{}\n", "coarse", sha256(b"{}").hexdigest())


if __name__ == "__main__":
    unittest.main()
