"""Controls for the C01 material selection and the per-stage uniform-state bounds."""
import gzip
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

import uniform_flow as flow


def references():
    if Path("index.json").is_file() and Path("evidence.tar.gz").is_file():
        return Path(".")
    return Path(__file__).resolve().parents[3] / "tests/reference/m2_transient_face"


def state(volume, rho=1.):
    v = flow.VELOCITY
    b = flow.FIELD
    e = 1. / (flow.GAMMA - 1.) + .5 * (rho * sum(x*x for x in v) + sum(x*x for x in b))
    return [rho*volume, *(rho*volume*x for x in v), e*volume]


class UniformFlowTests(unittest.TestCase):
    def test_finished_uniform_initialization_joins_base_name_version_and_uuid(self):
        selected = flow.select(references(), "p-28-1-012")
        native = Path(".") if Path("native.gz").is_file() else references().parent / "m2_event_initial_states/uniform-69"
        report = flow.review(selected, native)
        self.assertEqual(report["native"], "1aaf8570-a3bc-4d0d-8cd7-20fbfd52884d")
        self.assertEqual(report["raw"], "3a20134ea449b10c06319d1e8d7905e56c37312a18de7d96b4d057cb8a41afd0")
        self.assertTrue(report["passed"])
        self.assertEqual(report["stages"]["initial"]["owners_checked"], 69)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("native.gz", "native-case.json", "native-result.json", "native-inputs.json",
                         "native-terminal.json", "native-service.json", "native-acquisition.json"):
                (folder/name).write_bytes((native/name).read_bytes())
            file = folder / "native-acquisition.json"
            original = json.loads(file.read_bytes())
            for change in ({"workflow": original["workflow"] + ".1"}, {"workflow": "different-base"},
                           {"uuid": selected["geometry_workflow"]}, {"case": "0"*64}):
                file.write_bytes(flow.encoded({**original, **change}))
                with self.assertRaisesRegex(ValueError, "original finished native workflow"):
                    flow.review(selected, folder)
            file.write_bytes(flow.encoded(original))
            file = folder / "native-terminal.json"
            terminal = json.loads(file.read_bytes())
            for change in ({"version": 2}, {"version": True}, {"workflow": terminal["name"] + ".2"}):
                file.write_bytes(flow.encoded({**terminal, **change}))
                with self.assertRaisesRegex(ValueError, "original finished native workflow"):
                    flow.review(selected, folder)

    def test_original_nonuniform_stage_cannot_pass_as_a_uniform_flow(self):
        case = "p-28-1-012"
        with tarfile.open(references() / "evidence.tar.gz") as archive:
            literal = json.load(archive.extractfile(case + "/literal.json"))
        prefix_file = Path("original-prefix.gz")
        if prefix_file.is_file():
            raw = gzip.decompress(prefix_file.read_bytes())
            pins = Path("original-origins.json").read_bytes()
        else:
            d = references().parent / "m2_event_stage_moments/60a562b249/full-contact"
            parent = json.loads((d / "level-8.json").read_bytes())
            with tarfile.open(d / parent["evidence"]["file"]) as archive:
                pins = archive.extractfile("review/inputs/origins.json").read()
            with gzip.open(d / parent["stdout"]["ordered_parts"][0]["file"], "rb") as stream:
                lines, intervals = [], 0
                for line in stream:
                    lines.append(line)
                    if line.startswith(b"INTERVAL "):
                        intervals += 1
                        if intervals == 2:
                            break
            raw = b"".join(lines)
        self.assertEqual(flow.sha(raw), "d761b0138528a7151edeaa872e3b4051b15d0426bd9f7afd16b5b522b837bcbf")
        self.assertEqual(flow.sha(pins), "0d0ef34095c969fc3b9d98bb3baf4f1286becc8f3e1d296da5a463b2c3e650b5")
        seen = flow.UniformHistory(s["id"] for s in literal["sites"])

        class FirstIntervalChecked(Exception):
            pass

        def observe(tick, cells):
            seen.observe(tick, cells)
            raise FirstIntervalChecked

        with self.assertRaises(FirstIntervalChecked):
            flow.coupled_branch(io.BytesIO(raw), literal, json.loads(pins), observe_cells=observe)
        self.assertEqual(seen.intervals, 1)
        self.assertFalse(seen.passed())
        for stage in ("predictor", "corrector"):
            self.assertEqual(seen.stages[stage]["owners_checked"], 69)
            self.assertGreater(seen.stages[stage]["maxima"]["density"]["scaled"], flow.DRIFT_LIMIT)

    def test_measured_topology_keeps_all_sites_and_changes_only_the_material(self):
        folder = references()
        case = "p-28-1-012"
        selected = flow.select(folder,case)
        with tarfile.open(folder / "evidence.tar.gz") as archive:
            original = json.load(archive.extractfile(case + "/literal.json"))
        literal = selected["literal"]
        self.assertEqual(selected["original_literal"], "019af2eb5a01fe7a271a51eae0fe0418a93193e13d4c17ab2a16a40793057bbc")
        self.assertEqual({**original,"field_parameters":flow.uniform_material()}, literal)
        self.assertNotEqual(original["field_parameters"], literal["field_parameters"])
        args = selected["arguments"]
        self.assertEqual(list(map(flow.number,args[:14])), [5./3., 1.,1.,0.,0.,0.,0., .3,-.2,.4, .2,.1,-.3, .1])
        header,*rows = args[-1].splitlines()
        self.assertEqual(header, "domain periodic 0.0 0.0 0.0 1.0 1.0 1.0")
        self.assertEqual(len(rows),69)
        for line,site in zip(rows,original["sites"]):
            tokens = line.split()
            self.assertEqual(tokens[:2],["cell",site["id"]])
            self.assertEqual(list(map(float,tokens[2:5])), list(map(flow.number,site["position"])))
            self.assertEqual(list(map(int,tokens[5:8])), site["winding"])
            self.assertEqual(list(map(float,tokens[8:11])), list(map(flow.number,site["velocity"])))

    def test_a_changed_archive_and_an_unregistered_field_each_reject(self):
        folder = references()
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            (dest/"index.json").write_bytes((folder/"index.json").read_bytes())
            (dest/"evidence.tar.gz").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"original periodic path archive"):
                flow.select(dest,"p-28-1-012")
        literal = flow.select(folder,"p-28-1-012")["literal"]
        literal["field_parameters"]["potential_amplitude"] = "3ff0000000000000"
        with self.assertRaisesRegex(ValueError,"registered uniform C01 fields"):
            flow.native_arguments(literal)

    def test_opposing_cell_density_errors_survive_a_passing_global_budget(self):
        h = flow.UniformHistory(["a","b"])
        rows = [(i,.5,state(.5,rho),flow.FIELD,flow.FIELD,(0.,)*3,0.) for i,rho in [("a",.99),("b",1.01)]]
        h.stages["corrector"] = h.stage("corrector",16,rows)
        s = h.stages["corrector"]
        self.assertLess(max(s["gas_budget"]), 2e-15)
        self.assertAlmostEqual(s["maxima"]["density"]["scaled"], .01)
        self.assertFalse(h.passed())

    def test_predictor_induction_and_corrector_gauge_have_separate_witnesses(self):
        zero = (0.,)*3
        q = state(1.)
        cell = dict(v=1.,states=[(q,flow.FIELD),(q,flow.FIELD)],targets=[flow.FIELD,flow.FIELD],
                    potential=[(zero,0.),(zero,0.)])
        h = flow.UniformHistory(["owner"])
        h.observe(8,{"owner":cell})
        self.assertTrue(h.passed())
        cell["targets"][0] = (.21,.1,-.3)
        cell["potential"][1] = ((0.,-1e-5,0.),2e-5)
        h.observe(16,{"owner":cell})
        p, c = (h.stages[k]["maxima"] for k in ("predictor","corrector"))
        self.assertEqual(p["induction_target"], {"scaled":abs(.21-.2)/h.bscale,"owner":"owner","tick":16})
        self.assertEqual((p["potential"]["scaled"],p["phi"]["scaled"],c["induction_target"]["scaled"]), (0.,0.,0.))
        self.assertEqual(c["potential"]["scaled"], 1e-5/h.bscale)
        self.assertEqual(c["phi"]["scaled"], 2e-5/(h.bscale*h.speed))
        self.assertFalse(h.passed())

    def test_pressure_recovery_uses_the_actual_magnetic_energy(self):
        h = flow.UniformHistory(["owner"])
        stronger = (.6,.1,-.3)
        q = state(1.)
        h.stages["predictor"] = h.stage("predictor",2,[("owner",1.,q,stronger,flow.FIELD,(0.,)*3,0.)])
        expected = 1. - .5*(flow.GAMMA-1.)*(.6**2-.2**2)
        self.assertAlmostEqual(h.stages["predictor"]["min_pressure"], expected)
        self.assertAlmostEqual(h.stages["predictor"]["maxima"]["pressure"]["scaled"], 1.-expected)
        q[4] = .01
        with self.assertRaisesRegex(ValueError,"positive recovered C01 pressure"):
            h.stage("corrector",2,[("owner",1.,q,stronger,flow.FIELD,(0.,)*3,0.)])

    def test_incomplete_or_repeated_owners_and_repeated_ticks_reject(self):
        row = ("a",.5,state(.5),flow.FIELD,None,(0.,)*3,0.)
        h = flow.UniformHistory(["a","b"])
        with self.assertRaisesRegex(ValueError,"complete C01 owner set"):
            h.stage("initial",0,[row])
        with self.assertRaisesRegex(ValueError,"positive unique C01 cell"):
            h.stage("initial",0,[row,row])
        q = state(.5)
        cell = dict(v=.5,states=[(q,flow.FIELD)]*2,targets=[flow.FIELD]*2,potential=[((0.,)*3,0.)]*2)
        h.observe(4,{"a":cell,"b":cell})
        with self.assertRaisesRegex(ValueError,"increasing accepted ticks"):
            h.observe(4,{"a":cell,"b":cell})
