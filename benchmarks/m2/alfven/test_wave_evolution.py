"""Independent literal, replay and rejection controls for the C02 full-period measurements."""
from collections import Counter
from fractions import Fraction as F
import copy
import gzip
import hashlib
import io
from itertools import product
import json
import math
import os
from pathlib import Path
import tempfile
import struct
import unittest
from unittest.mock import patch
from uuid import UUID

import galaxy_geometry3_general_reference as exact
from evolution_inputs import (BLENDED_CELL_AVERAGES, COMPACT_CELL_AVERAGES, COMPACT_MESH_SCALED_RESIDUAL,
                              COMPACT_PROJECTED_INITIAL, COMPACT_RESIDUAL_CORRECTION,
                              LOW_DISSIPATION_POINT, QUADRATIC_CELL_AVERAGES, RIGID_REST_FRAME,
                              RIGID_REST_OPTION, WIDE_CENTER_COMPACT_JUMP)
from evolution_segments import invocation
from jitter_geometry import FixedCartesianCover, PeriodicCover, cycle
from oblique_wave import AMPLITUDE, END, E1, E2, GAMMA, GUIDE, point
from review_evolution import (check_motion, compare_cell, header, initial_scales, ladder, measure, newton_period,
                              period_workflows, phase_rotation, read_newton_period, rotated_mean, verify_uploads)


OWNER = f"{73:016x}{0:016x}"


def words(values):
    return " ".join(struct.pack(">d",float(x)).hex() for x in values)


def cube_stream(motion="rigid"):
    """One whole-box cell has exactly zero volume-mean transverse Fourier field."""
    v = (2.,-1.,.5) if motion=="rigid" else (0.,0.,0.)
    start = (.5,.5,.5)
    energy = .1/(GAMMA-1)+.5+AMPLITUDE**2
    conserved = [1.,0.,0.,0.,energy]
    scales = initial_scales(conserved)
    pressure = (GAMMA-1)*(energy-.5)
    field_scale = math.sqrt(1+AMPLITUDE**2)
    rows = ["m2c-oblique-alfven-v1 Travelling 1 1 "+words([END,GAMMA,field_scale,*GUIDE,0,0,0,*scales])]
    for step,time in enumerate((0.,END)):
        times = [0.,time,time,1.]
        if step:
            state = [*times,0.,0.,0.,1.,pressure,*conserved,*GUIDE,0.,0.,0.,0.,0.,0.,*([0.]*6)]
            for label in ("predictor","corrector"):
                rows.append(f"STAGE 1 {label} 0 1 3 0 0 0 "+words(state))
        pos=[x+u*time for x,u in zip(start,v)]
        winding=[math.floor(x) for x in pos]
        pos=[x-w for x,w in zip(pos,winding)]
        a=list(point(pos,time,0)["potential"])
        fields=[*pos,0.,0.,0.,1.,*conserved,*a,0.,*GUIDE,1.,pressure,*conserved,*GUIDE,*a,0.,0.,0.]
        rows.append(f"SNAPSHOT {step} 1 3 "+words([time]))
        rows.append(f"CELL {OWNER} "+" ".join(map(str,winding))+" "+words(fields))
        for axis in range(3):
            for sign in (-1,1):
                image=[sign if k==axis else 0 for k in range(3)]
                corners=[]
                for u,vv in ((-1,-1),(1,-1),(1,1),(-1,1)):
                    corner=[0.,0.,0.]
                    corner[axis]=sign/2
                    corner[(axis+1)%3]=u/2
                    corner[(axis+2)%3]=vv/2
                    corners.append(corner)
                if sign<0:
                    corners.reverse()
                rows.append(f"POLYGON {OWNER} {axis} {sign} {OWNER} "+" ".join(map(str,image))+
                            " 4 "+words(x for c in corners for x in c))
        rows.append(f"END_SNAPSHOT {step}")
    return rows


def review_cube(rows, motion="rigid", **profile):
    raw=("\n".join(rows)+"\n").encode("ascii")
    report=dict(counts=dict(Counter(s.split()[0] for s in rows)),stdout_sha256=hashlib.sha256(raw).hexdigest(),
                native_stdout_bytes=len(raw))
    case=dict(n=1,threads=1,wave="travelling",cap_count=1,motion=motion,**profile)
    velocity=(2,-1,F(1,2)) if motion=="rigid" else (0,0,0)
    return measure(io.BytesIO(gzip.compress(raw)),case,report,{OWNER:(F(1,2),)*3},{OWNER:velocity},1)


def reports():
    out=[]
    for n in (8,16,32,64):
        c=dict(n=n,wave="travelling",mesh="jitter",motion="deforming",cap_count=16*n,source="c"*40,
               build=str(UUID(int=1)),binary="a"*64)
        state=dict(cells=n**3,gas_budget=0.,scaled_mean_drift=0.,minimum_density=1.,minimum_pressure=.1)
        stages=dict(gas_budget=0.,mean_field=0.,minimum_density=1.,minimum_pressure=.1,gcl=0.,solve_residual=0.)
        out.append(dict(schema="m2c-full-period-wave-v1",workflow=str(UUID(int=n)),case=c,passed=True,
                        heun_stages=2*c["cap_count"],initial=dict(state,step=0,time=0.),extrema=stages,
                        checks=dict.fromkeys(("gas_budgets","mean_field","positive_stages","gcl","projection"),True),
                        final=dict(state,step=c["cap_count"],time=END,B_L1_over_amplitude=32./n**2)))
    return out


def linked_reports():
    rows = reports()
    for row in rows:
        row["case"]["face_reconstruction"] = COMPACT_RESIDUAL_CORRECTION
        row["extrema"]["quadratic_face_fallbacks"] = 0
        row["checks"]["quadratic_face_coverage"] = True
    linked = rows[1]
    del linked["workflow"]
    linked["schema"] = "m2c-segmented-full-period-wave-v1"
    ids = [str(UUID(int=128)), str(UUID(int=129))]
    steps = linked["final"]["step"]
    middle = steps // 2
    prior = dict(workflow=ids[0], step=middle, bytes=4001, sha256="a"*64)
    linked["segments"] = [
        dict(workflow=ids[0], request=dict(steps=middle, seconds=1000, previous=None)),
        dict(workflow=ids[1], request=dict(steps=middle, seconds=1000, previous=prior)),
    ]
    linked["assembled"] = dict(part_count=2, final_time=END, accepted_steps=steps, final_checkpoint="b"*64,
        segments=[dict(first=0, last=middle, time=END/2, parent="-", finished=False, size=4001, digest="a"*64),
                  dict(first=middle, last=steps, time=END, parent="a"*64, finished=True, size=4002, digest="b"*64)])
    return rows, ids


def newton_report(row, *, slurm):
    science = {key: copy.deepcopy(value) for key, value in row.items()
               if key not in {"case", "schema", "workflow"}}
    n = row["case"]["n"]
    origin = dict(kind="slurm" if slurm else "login",
                  input_manifest_sha256="a"*64, native_stdout_sha256=f"{n:064x}",
                  review_sha256="b"*64)
    if slurm:
        origin.update(native_job_id=str(n), review_job_id=str(100+n))
    return newton_period(copy.deepcopy(row["case"]), science, origin)


class WaveEvolutionTests(unittest.TestCase):
    def test_dual_proposal_matches_exact_periodic_cells_after_deformation(self):
        points = {f"{73:016x}{i:016x}": tuple(F(2*k+1, 4) for k in xyz)
                  for i, xyz in enumerate(product(range(2), repeat=3))}
        moved = {}
        winding = {}
        for i, (owner, point) in enumerate(points.items()):
            lifted = tuple(x + shift + F((i*(j+1)) % 7 - 3, 128)
                           for j, (x, shift) in enumerate(zip(point, (F(3, 8), F(-1, 2), F(5, 16)))))
            winding[owner] = tuple(math.floor(x) for x in lifted)
            moved[owner] = tuple(x % 1 for x in lifted)
        clipped = PeriodicCover(2, moved, original=points, winding=winding)
        proposed = PeriodicCover(2, moved, original=points, winding=winding, dual_proposal=True)
        accepted = 0
        for owner in points:
            polygons, certificate = proposed.polygons(owner)
            reference, _ = clipped.polygons(owner)
            self.assertEqual(polygons, reference)
            accepted += certificate["vertex_enumeration"] == "certified-dual-proposal"
        self.assertGreater(accepted, 0)
        self.assertTrue(any(any(turns) for turns in winding.values()))

    def test_unclosed_dual_proposal_falls_back_to_complete_exact_cells(self):
        points = {f"{73:016x}{i:016x}": tuple(F(2*k+1, 4) for k in xyz)
                  for i, xyz in enumerate(product(range(2), repeat=3))}
        oracle = PeriodicCover(2, points)
        cover = PeriodicCover(2, points, dual_proposal=True)
        with patch.object(exact, "proposed_vertices", return_value=iter(())):
            actual, proof = cover.polygons(OWNER)
        expected, _ = oracle.polygons(OWNER)
        self.assertEqual(actual, expected)
        self.assertEqual(proof["vertex_enumeration"], "exact-edge-walk")

    def test_fixed_cartesian_cells_match_all_certified_periodic_faces(self):
        for n in (1, 2, 4):
            points = {f"{73:016x}{i:016x}": tuple(F(2*k+1,2*n) for k in xyz)
                      for i, xyz in enumerate(product(range(n),repeat=3))}
            cartesian = FixedCartesianCover(n, points)
            clipped = PeriodicCover(n, points)
            for owner in points:
                a, va, fa = cartesian.cell(owner)
                b, vb, fb = clipped.cell(owner)
                self.assertEqual(va, vb)
                self.assertEqual(sorted(fa), sorted(fb))
                for name in ("id", "position", "volume", "centroid_offset"):
                    self.assertEqual(a[name], b[name])
                lo, hi = (list(map(F, cell["harmonic_bounds"])) for cell in (a, b))
                for index in (0, 2):
                    self.assertLessEqual(max(lo[index], hi[index]), min(lo[index+1], hi[index+1]))

    def test_fixed_cartesian_rejects_any_moved_or_renumbered_site(self):
        points = {f"{73:016x}{i:016x}": tuple(F(2*k+1,4) for k in xyz)
                  for i, xyz in enumerate(product(range(2),repeat=3))}
        moved = dict(points)
        moved[OWNER] = (F(1,8), F(1,4), F(1,4))
        peer = f"{73:016x}{1:016x}"
        reordered = dict(points, **{OWNER: points[peer], peer: points[OWNER]})
        for bad in (moved, reordered):
            with self.assertRaisesRegex(ValueError, "exact centered Cartesian generator"):
                FixedCartesianCover(2, bad)

    def test_occupied_and_empty_endpoint_bins_match_exhaustive_periodic_polygons(self):
        original={str(i):tuple(F(2*k+1,4) for k in xyz) for i,xyz in enumerate(product(range(2),repeat=3))}
        final=dict(original)
        final["0"]=(F(7,8),F(1,4),F(1,4))
        winding=dict.fromkeys(original,(0,0,0))
        winding["0"]=(-1,0,0)
        cover=PeriodicCover(2,final,original=original,winding=winding)
        self.assertEqual(len(cover.bins),7)
        self.assertEqual(len(cover.bins[1,0,0]),2)
        self.assertEqual(cover.radius_squared,F(33,64))
        for owner in final:
            planes=exact.constraints(owner,cover.sites,(cover.width,)*3,winding)
            vertices, faces, _=exact.certified_surface(planes,cover.width,exact.exact_vertices(planes))
            expected={(p["other"],p["image"]):cycle([vertices[i] for i in ids]) for p,ids in faces}
            observed,_=cover.polygons(owner)
            self.assertEqual({k:cycle(v) for k,v in observed.items()},expected)

    def test_translated_original_partition_retains_the_rigid_cover_across_seams(self):
        initial={str(i):tuple(F(2*k+1,8) for k in xyz) for i,xyz in enumerate(product(range(4),repeat=3))}
        shift=(F(11,16),-F(5,16),F(3,16))
        lifted={i:tuple(v+s for v,s in zip(p,shift)) for i,p in initial.items()}
        ends={i:tuple(x%1 for x in p) for i,p in lifted.items()}
        w={i:tuple(math.floor(x) for x in p) for i,p in lifted.items()}
        fixed=PeriodicCover(4,initial)
        moving=PeriodicCover(4,ends,original=initial,winding=w,translation=shift)
        self.assertEqual(fixed.radius_squared,moving.radius_squared)
        f0=fixed.cell("0")[2]
        f1=moving.cell("0")[2]
        self.assertEqual(sorted(f0),sorted(f1))
        self.assertTrue(any(any(t) for t in w.values()))

    def test_time_phase_changes_travelling_field_and_preserves_standing_field(self):
        for parallel,basis in ((0,E1),(1,E2)):
            field=rotated_mean((1,1,0,0),phase_rotation(END/4,parallel),parallel)["magnetic"]
            for b,n,e in zip(field,GUIDE,basis):
                self.assertAlmostEqual(b,n+AMPLITUDE*e,places=14)

    def test_complete_rigid_crossing_and_stationary_endpoint_close_all_budgets(self):
        for motion in ("rigid","fixed"):
            result=review_cube(cube_stream(motion),motion)
            self.assertTrue(result["passed"],result["checks"])
            self.assertEqual(result["heun_stages"],2)
            self.assertEqual(result["final"]["faces"],3)
            self.assertLess(result["final"]["B_L1_over_amplitude"],1e-14)
            self.assertEqual(result["final"]["time"],END)

    def test_fixed_jitter_reuses_certified_geometry_for_both_endpoint_fields(self):
        rows = cube_stream("fixed")
        original = review_cube(rows, "fixed")
        with patch.object(PeriodicCover, "cell", autospec=True, side_effect=PeriodicCover.cell) as reconstructed:
            measured = review_cube(rows, "fixed", mesh="jitter")
        self.assertEqual(reconstructed.call_count, 1)
        self.assertEqual(measured, original)
        self.assertTrue(measured["passed"])

    def test_fixed_jitter_checks_both_sets_of_reported_polygons(self):
        original = cube_stream("fixed")
        polygons = [i for i, row in enumerate(original) if row.startswith("POLYGON ")]
        for corrupt in (polygons[0], polygons[-1]):
            with self.subTest(polygon=corrupt):
                rows = original.copy()
                fields = rows[corrupt].split()
                fields[-1] = words([.125])
                rows[corrupt] = " ".join(fields)
                with self.assertRaisesRegex(ValueError, "outward polygon differs"):
                    review_cube(rows, "fixed", mesh="jitter")

    def test_missing_predictor_and_different_corrector_cap_are_rejected(self):
        rows=cube_stream()
        index=next(i for i,s in enumerate(rows) if s.startswith("STAGE 1 predictor"))
        with self.assertRaisesRegex(ValueError,"Heun stage"):
            review_cube(rows[:index]+rows[index+1:])
        words_list=rows[index+1].split()
        words_list[12]=words([2.])
        rows[index+1]=" ".join(words_list)
        with self.assertRaisesRegex(ValueError,"different steps"):
            review_cube(rows)

    def test_interior_stage_gas_drift_fails_even_when_final_state_recovers(self):
        rows=cube_stream()
        index=next(i for i,s in enumerate(rows) if s.startswith("STAGE 1 predictor"))
        fields=rows[index].split()
        fields[18]=words([1.+1e-6])
        rows[index]=" ".join(fields)
        result=review_cube(rows)
        self.assertFalse(result["checks"]["gas_budgets"])
        self.assertFalse(result["passed"])
        self.assertEqual(result["final"]["gas_budget"],0.)

    def test_wrong_lift_or_stationary_generator_rejected(self):
        with self.assertRaisesRegex(ValueError,"lifted endpoint"):
            check_motion("g",(F(1,4),)*3,(0,0,0),(F(3,4),)*3,(1,1,1),F(1,2),8)
        with self.assertRaisesRegex(ValueError,"stationary"):
            check_motion("g",(F(1,4),)*3,(1,0,0),(F(1,4),)*3,(0,0,0),F(2),40)

    def test_reversed_native_face_and_changed_analytic_word_are_rejected(self):
        rows=cube_stream()
        i=max(i for i,s in enumerate(rows) if s.startswith("POLYGON"))
        f=rows[i].split()
        xyz=[f[k:k+3] for k in range(9,len(f),3)]
        with self.assertRaisesRegex(ValueError,"outward polygon"):
            review_cube(rows[:i]+[" ".join(f[:9]+[v for point in reversed(xyz) for v in point])]+rows[i+1:])
        i=max(i for i,s in enumerate(rows) if s.startswith("CELL"))
        f=rows[i].split()
        f[31]=words([0.])
        with self.assertRaisesRegex(ValueError,"exported analytic"):
            review_cube(rows[:i]+[" ".join(f)]+rows[i+1:])

    def test_finest_three_order_uncertainty_and_scaled_finest_gate(self):
        rows=reports()
        original=ladder(rows[::-1])
        self.assertTrue(original["passed"])
        self.assertAlmostEqual(original["finest_three_order"],2.)
        self.assertEqual(original["slope_standard_error"],0.)
        rows[2]["final"]["B_L1_over_amplitude"]*=1.2
        fit=ladder(rows)
        self.assertAlmostEqual(fit["finest_three_order"],2.)
        self.assertGreater(fit["slope_standard_error"],0.)
        for r in rows:
            r["final"]["B_L1_over_amplitude"]*=4
        self.assertFalse(ladder(rows)["checks"]["finest_relative_error"])
        rows[-1]["final"]["B_L1_over_amplitude"]=0.
        self.assertIsNone(ladder(rows)["finest_three_order"])

    def test_duplicate_uuid_mixed_cap_and_incomplete_final_time_rejected(self):
        for field,value,diagnostic in (("workflow",str(UUID(int=8)),"distinct"),("cap_count",32*64,"mixed"),
                                      ("time",0.,"endpoint")):
            rows=copy.deepcopy(reports())
            dest=rows[-1] if field=="workflow" else rows[-1]["case" if field=="cap_count" else "final"]
            dest[field]=value
            with self.assertRaisesRegex(ValueError,diagnostic):
                ladder(rows)
        rows=reports()
        rows[1]["extrema"]["mean_field"]=1.
        with self.assertRaisesRegex(ValueError,"contradicts"):
            ladder(rows)

    def test_newton_period_origins_preserve_the_scientific_ladder_gates(self):
        old = reports()
        prior = ladder(old)
        rows = [newton_report(row, slurm=(i >= 2)) for i, row in enumerate(old)]
        del rows[-1]["case"]["build"]
        fit = ladder(rows[::-1])
        self.assertIsNone(fit["native_builds"][-1])
        self.assertEqual(fit["schema"], "m2c-full-period-wave-ladder-v3")
        self.assertEqual(fit["checks"], prior["checks"])
        self.assertEqual(fit["B_L1_over_amplitude"], prior["B_L1_over_amplitude"])
        self.assertEqual(fit["finest_three_order"], prior["finest_three_order"])
        self.assertEqual(fit["native_runs"][2:], [["newton-slurm:32"], ["newton-slurm:64"]])
        rows[-1]["final"]["B_L1_over_amplitude"] = 0.03
        self.assertFalse(ladder(rows)["checks"]["finest_relative_error"])

    def test_newton_ladder_rejects_repeated_allocations_and_same_job_reviews(self):
        rows = [newton_report(row, slurm=True) for row in reports()]
        rows[-1]["origin"]["native_job_id"] = rows[-2]["origin"]["native_job_id"]
        with self.assertRaisesRegex(ValueError, "four distinct"):
            ladder(rows)
        rows = [newton_report(row, slurm=True) for row in reports()]
        rows[-1]["origin"]["review_job_id"] = rows[-1]["origin"]["native_job_id"]
        with self.assertRaisesRegex(ValueError, "share a job"):
            ladder(rows)
        rows[-1]["origin"]["review_job_id"] = "0164"
        with self.assertRaisesRegex(ValueError, "invalid Newton Slurm job identity"):
            ladder(rows)
        rows = [newton_report(row, slurm=False) for row in reports()]
        rows[-1]["origin"]["native_stdout_sha256"] = rows[-2]["origin"]["native_stdout_sha256"]
        with self.assertRaisesRegex(ValueError, "four distinct"):
            ladder(rows)

    def test_slurm_review_publishes_the_original_manifest_with_the_period(self):
        import review_slurm_wave_period as slurm_review

        row = reports()[0]
        case = row["case"]
        science = {k: row[k] for k in ("initial", "final", "heun_stages", "extrema", "checks", "passed")}
        trace = b"original native trace\n"
        native = dict(slurm_job="759", stdout_sha256=hashlib.sha256(trace).hexdigest())
        harmonics = dict(initial={"amplitude_ratio": 1.}, final={"amplitude_ratio": .9})
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            output = directory / "output"
            output.mkdir()
            (directory / "case.json").write_text(json.dumps(case))
            manifest = b"original scientific inputs\n"
            (directory / "inputs.sha256").write_bytes(manifest)
            (directory / "stdout.gz").write_bytes(gzip.compress(trace))
            job = patch.dict(os.environ, {"SLURM_JOB_ID": "760"})
            replay = patch.object(slurm_review, "replay", return_value=(case, native, science))
            fit = patch.object(slurm_review, "fit_period", return_value=harmonics)
            with job, replay, fit:
                slurm_review.review(directory, {}, output)
            period = json.loads((output / "period.json").read_bytes())
            self.assertEqual(period_workflows(period), ["newton-slurm:759"])
            self.assertEqual(period["origin"]["review_job_id"], "760")
            self.assertEqual(period["origin"]["input_manifest_sha256"], hashlib.sha256(manifest).hexdigest())
            self.assertTrue(period["passed"])
            self.assertEqual(json.loads((output / "harmonics.json").read_bytes())["final"], harmonics["final"])

    def test_newton_segmented_period_binds_all_native_jobs_and_parent_checkpoints(self):
        rows, _ = linked_reports()
        linked = rows[1]
        case = linked["case"].copy()
        del case["build"]
        science = {k: linked[k] for k in ("initial", "final", "heun_stages", "extrema", "checks", "passed")}
        assembled = dict(linked["assembled"], sha256="d"*64)
        origin = dict(kind="slurm-chain", native_job_ids=["730", "732"], review_job_id="734",
                      native_stdout_sha256=assembled["sha256"])
        chain = [dict(job=job, checkpoint=marker.copy())
                 for job, marker in zip(origin["native_job_ids"], assembled["segments"])]
        review = dict(schema="m2c-slurm-rigid-rest32-period-v1", case=case, job="734", chain=chain,
                      physical=science, assembled=assembled, passed=True)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            case_file, inputs, captured, origin_file = (directory / name for name in
                                                        ("case.json", "inputs.sha256", "review.json", "origin.json"))
            case_file.write_text(json.dumps(case))
            inputs.write_text("original manifest")
            origin["input_manifest_sha256"] = hashlib.sha256(inputs.read_bytes()).hexdigest()

            def period():
                captured.write_text(json.dumps(review))
                origin["review_sha256"] = hashlib.sha256(captured.read_bytes()).hexdigest()
                origin_file.write_text(json.dumps(origin))
                return read_newton_period(case_file, captured, inputs, origin_file)

            report = period()
            self.assertEqual(period_workflows(report), ["newton-slurm:730", "newton-slurm:732"])
            cohort = list(rows)
            cohort[1] = report
            self.assertTrue(ladder(cohort)["passed"])
            report["origin"]["native_job_ids"][-1] = "730"
            with self.assertRaisesRegex(ValueError, "duplicate Newton"):
                period_workflows(report)
            chain[-1]["checkpoint"]["parent"] = "0"*64
            with self.assertRaisesRegex(ValueError, "continuous Newton restart checkpoint chain"):
                period()

    def test_residual_segment_commands_distinguish_the_mesh_scaled_profile(self):
        previous = dict(workflow=str(UUID(int=47)), step=47, bytes=123, sha256="a"*64)
        for profile, stem in (
            (COMPACT_RESIDUAL_CORRECTION, "residual-segment-v1"),
            (COMPACT_MESH_SCALED_RESIDUAL, "mesh-scaled-residual-segment-v1"),
            (COMPACT_PROJECTED_INITIAL, "projected-initial-segment-v1"),
        ):
            case = dict(args=["evolve-"+profile,"standing","catalog.txt","4","128"],
                        face_reconstruction=profile, seconds=100)
            args = ["standing","catalog.txt","4","128","81"]
            self.assertEqual(invocation(case, dict(steps=81, seconds=90, previous=None)),
                             ["evolve-"+stem, *args, "checkpoint.bin"])
            self.assertEqual(invocation(case, dict(steps=81, seconds=90, previous=previous)),
                             ["resume-"+stem, *args, "previous.bin", "checkpoint.bin"])
        rows, _ = linked_reports()
        for row in rows:
            row["case"]["face_reconstruction"] = COMPACT_MESH_SCALED_RESIDUAL
        self.assertTrue(ladder(rows)["passed"])

    def test_mesh_rest_frame_is_kept_on_initial_and_resumed_segments(self):
        from slurm_residual_segments import slurm_invocation

        previous = dict(workflow=str(UUID(int=47)), step=47, bytes=123, sha256="a"*64)
        slurm = dict(slurm=dict(array_id="228", task=0, job_id="229"),
                     step=47, bytes=123, sha256="a"*64)
        for profile, stem in (
            (COMPACT_MESH_SCALED_RESIDUAL, "mesh-scaled-residual-segment-v1"),
            (COMPACT_PROJECTED_INITIAL, "projected-initial-segment-v1"),
        ):
            with self.subTest(profile=profile):
                args = ["standing", "catalog.txt", "4", "128"]
                case = dict(frame=RIGID_REST_FRAME, motion="rigid", seconds=100,
                            args=[RIGID_REST_OPTION, "evolve-" + profile, *args], face_reconstruction=profile)
                request = dict(steps=81, seconds=90, previous=None)
                self.assertEqual(invocation(case, request),
                                 [RIGID_REST_OPTION, "evolve-" + stem, *args, "81", "checkpoint.bin"])
                resume = [RIGID_REST_OPTION, "resume-" + stem, *args, "81", "previous.bin", "checkpoint.bin"]
                self.assertEqual(invocation(case, dict(request, previous=previous)), resume)
                self.assertEqual(slurm_invocation(case, dict(request, previous=slurm)), resume)

                self.assertRaisesRegex(ValueError, "registered rigid mesh rest frame",
                                       invocation, dict(case, motion="deforming"), request)
                self.assertRaisesRegex(ValueError, "registered mesh rest-frame segment command",
                                       invocation, dict(case, args=case["args"][1:]), request)
                self.assertRaisesRegex(ValueError, "registered mesh rest-frame segment command",
                                       invocation, dict(case, face_reconstruction=COMPACT_RESIDUAL_CORRECTION), request)
                del case["frame"]
                self.assertRaisesRegex(ValueError, "mesh rest-frame command requires",
                                       invocation, case, request)

    def test_projected_initial_review_checks_the_original_analytic_reference(self):
        rows = cube_stream("fixed")
        initial = next(i for i, row in enumerate(rows) if row.startswith("CELL "))
        fields = rows[initial].split()
        fields[17] = words([0.01])
        rows[initial] = " ".join(fields)
        i = next(i for i, row in enumerate(rows) if row.startswith("STAGE 1 corrector"))
        rows.insert(i + 1, "FACE_RECONSTRUCTION 1 0 0")
        tag = "m2c-oblique-alfven-"
        rows[0] = rows[0].replace(tag + "v1", tag + COMPACT_MESH_SCALED_RESIDUAL)
        with self.assertRaisesRegex(ValueError, "centroid_potential"):
            review_cube(rows, "fixed", face_reconstruction=COMPACT_MESH_SCALED_RESIDUAL)

        rows[0] = rows[0].replace(COMPACT_MESH_SCALED_RESIDUAL, COMPACT_PROJECTED_INITIAL)
        checked = review_cube(rows, "fixed", face_reconstruction=COMPACT_PROJECTED_INITIAL)
        self.assertTrue(checked["passed"])
        self.assertGreater(checked["initial"]["A_L1"], 0.)
        fields[34] = words([0.01])
        rows[initial] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "analytic references"):
            review_cube(rows, "fixed", face_reconstruction=COMPACT_PROJECTED_INITIAL)

    def test_projected_boosted_initial_review_preserves_gas_guide_and_cleaning_checks(self):
        row = next(line for line in cube_stream("fixed") if line.startswith("CELL "))
        values = [struct.unpack(">d", bytes.fromhex(word))[0] for word in row.split()[5:]]
        cell = dict(id=OWNER, position=[.5]*3, centroid_offset=[0.]*3, volume=1.,
                    harmonic_bounds=[0]*4)
        boost = (-2., 1., -.5)
        for start in (7, 21):
            values[start+1:start+4] = boost
            values[start+4] += .5 * sum(speed*speed for speed in boost)
        rotation = phase_rotation(0., 0, boost)
        values[12] += .001
        self.assertAlmostEqual(compare_cell(values, cell, rotation, 0., 0, boost,
                                            projected_initial=True)[1], .001)
        with self.assertRaisesRegex(ValueError, "boosted centroid potential"):
            compare_cell(values, cell, rotation, 0., 0, boost)
        bad_cleaning = values.copy()
        bad_cleaning[15] = .01
        with self.assertRaisesRegex(ValueError, "boosted analytic initialization"):
            compare_cell(bad_cleaning, cell, rotation, 0., 0, boost, projected_initial=True)
        changed_gas = values.copy()
        changed_gas[11] += .01
        changed_gas[20] += (GAMMA - 1.) * .01
        with self.assertRaisesRegex(ValueError, "boosted analytic initialization"):
            compare_cell(changed_gas, cell, rotation, 0., 0, boost, projected_initial=True)
        changed_guide = values.copy()
        changed_guide[26] += .01
        with self.assertRaisesRegex(ValueError, "analytic references"):
            compare_cell(changed_guide, cell, rotation, 0., 0, boost, projected_initial=True)

    def test_checkpointed_and_ordinary_periods_use_the_same_ladder_gates(self):
        rows, ids = linked_reports()
        fit = ladder(rows[::-1])
        self.assertEqual(fit["schema"], "m2c-full-period-wave-ladder-v2")
        self.assertEqual(fit["native_workflows"], [[rows[0]["workflow"]], ids,
                                                  [rows[2]["workflow"]], [rows[3]["workflow"]]])
        self.assertAlmostEqual(fit["finest_three_order"], 2.)
        self.assertTrue(fit["passed"])
        rows[1]["extrema"]["quadratic_face_fallbacks"] = 1
        with self.assertRaisesRegex(ValueError, "contradicts"):
            ladder(rows)

    def test_ladder_rejects_broken_duplicate_and_unfinished_checkpoint_links(self):
        rows, _ = linked_reports()
        rows[1]["segments"][1]["request"]["previous"]["sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "contiguous reviewed checkpoint chain"):
            ladder(rows)
        rows, _ = linked_reports()
        rows[1]["segments"][1]["workflow"] = rows[0]["workflow"]
        with self.assertRaisesRegex(ValueError, "distinct original"):
            ladder(rows)
        rows, _ = linked_reports()
        rows[1]["assembled"]["segments"][-1]["finished"] = False
        with self.assertRaisesRegex(ValueError, "contiguous reviewed checkpoint chain"):
            ladder(rows)

    def test_slurm_checkpoint_ladder_retains_the_original_physical_gates(self):
        rows, ids = linked_reports()
        original = ladder(rows)
        linked = rows[1]
        linked["schema"] = "m2c-segmented-full-period-wave-v2"
        middle, last = linked["segments"]
        final = linked["assembled"]["segments"][-1]
        cut = (final["first"] + final["last"]) // 2
        checkpoint = dict(slurm=dict(array_id="228", task=0, job_id="229"),
                          step=cut, bytes=4003, sha256="d"*64)
        intermediate = dict(first=final["first"], last=cut, time=END*.75, parent="a"*64,
                            finished=False, size=checkpoint["bytes"], digest=checkpoint["sha256"])
        linked["assembled"]["segments"].insert(1, intermediate)
        linked["assembled"]["part_count"] = 3
        middle_slurm = dict(slurm=checkpoint["slurm"], request=dict(last["request"], steps=cut-final["first"]))
        final["first"], final["parent"] = cut, checkpoint["sha256"]
        final_slurm = dict(slurm=dict(array_id="231", task=0, job_id="232"),
                           request=dict(last["request"], steps=final["last"]-cut, previous=checkpoint))
        linked["segments"] = [middle, middle_slurm, final_slurm]
        result = ladder(rows)
        self.assertEqual(result["schema"], "m2c-full-period-wave-ladder-v3")
        self.assertEqual(result["native_origins"][1], [ids[0], "slurm/229", "slurm/232"])
        for key in ("checks", "finest_three_order", "B_L1_over_amplitude", "passed"):
            self.assertEqual(result[key], original[key])
        for profile in (COMPACT_MESH_SCALED_RESIDUAL, COMPACT_PROJECTED_INITIAL):
            with self.subTest(profile=profile):
                for row in rows:
                    row["case"]["face_reconstruction"] = profile
                resumed = ladder(rows)
                self.assertEqual(resumed["face_reconstruction"], profile)
                self.assertEqual(resumed["native_origins"], result["native_origins"])
                self.assertEqual(resumed["checks"], original["checks"])
        wrong = copy.deepcopy(checkpoint)
        wrong["slurm"]["task"] = 1
        final_slurm["request"]["previous"] = wrong
        with self.assertRaisesRegex(ValueError, "contiguous reviewed checkpoint chain"):
            ladder(rows)

    def test_slurm_resume_uses_the_same_native_argv_as_a_reana_checkpoint(self):
        from evolution_segments import invocation
        from slurm_residual_segments import slurm_invocation

        rows, _ = linked_reports()
        case = dict(rows[1]["case"], seconds=1200, args=["evolve", "travelling", "catalog.txt", "4", "256"])
        original = rows[1]["segments"][1]["request"]
        previous = dict(original["previous"])
        del previous["workflow"]
        previous["slurm"] = dict(array_id="228", task=0, job_id="229")
        request = dict(original, previous=previous)
        for profile, mode in (
                (COMPACT_RESIDUAL_CORRECTION, "resume-residual-segment-v1"),
                (COMPACT_MESH_SCALED_RESIDUAL, "resume-mesh-scaled-residual-segment-v1"),
                (COMPACT_PROJECTED_INITIAL, "resume-projected-initial-segment-v1")):
            with self.subTest(profile=profile):
                selected = dict(case, face_reconstruction=profile)
                argv = slurm_invocation(selected, request)
                self.assertEqual(argv[0], mode)
                self.assertEqual(argv, invocation(selected, original))
        previous["slurm"]["array_id"] = "0228"
        with self.assertRaisesRegex(ValueError, "native Slurm task identity"):
            slurm_invocation(case, request)

    def test_induction_profile_cannot_change_between_trace_and_case_or_ladder_levels(self):
        original = cube_stream()[0].encode("ascii")
        modified = original.replace(b"m2c-oblique-alfven-v1", b"m2c-oblique-alfven-" + LOW_DISSIPATION_POINT.encode(), 1)
        baseline = dict(wave="travelling", threads=1, cap_count=1)
        alternative = dict(baseline, induction_transport=LOW_DISSIPATION_POINT)
        self.assertEqual(header(modified, alternative, 0), header(original, baseline, 0))
        for trace, case in ((original, alternative), (modified, baseline)):
            with self.assertRaisesRegex(ValueError, "wave evolution header"):
                header(trace, case, 0)
        rows = reports()
        rows[0]["case"]["induction_transport"] = LOW_DISSIPATION_POINT
        with self.assertRaisesRegex(ValueError, "mixed .*induction profile"):
            ladder(rows)
        for row in rows:
            row["case"]["induction_transport"] = LOW_DISSIPATION_POINT
        result = ladder(rows)
        self.assertEqual(result["induction_transport"], LOW_DISSIPATION_POINT)
        self.assertTrue(result["passed"])

    def test_quadratic_face_trace_counts_both_stages_and_rejects_mixed_profiles(self):
        baseline = cube_stream()
        for version, other in ((QUADRATIC_CELL_AVERAGES, COMPACT_CELL_AVERAGES),
                               (COMPACT_CELL_AVERAGES, QUADRATIC_CELL_AVERAGES),
                               (BLENDED_CELL_AVERAGES, COMPACT_CELL_AVERAGES),
                               (COMPACT_CELL_AVERAGES, BLENDED_CELL_AVERAGES),
                               (WIDE_CENTER_COMPACT_JUMP, COMPACT_CELL_AVERAGES),
                               (COMPACT_CELL_AVERAGES, WIDE_CENTER_COMPACT_JUMP)):
            rows = list(baseline)
            rows[0] = rows[0].replace("alfven-v1", "alfven-" + version)
            i = next(i for i, row in enumerate(rows) if row.startswith("SNAPSHOT 1"))
            with self.assertRaisesRegex(ValueError, "missing or invalid face reconstruction counts"):
                review_cube(rows, face_reconstruction=version)
            rows.insert(i, "FACE_RECONSTRUCTION 1 0 0")
            report = review_cube(rows, face_reconstruction=version)
            self.assertTrue(report["passed"])
            self.assertEqual(report["extrema"]["quadratic_face_fallbacks"], 0)
            with self.assertRaisesRegex(ValueError, "wave evolution header"):
                review_cube(rows, face_reconstruction=other)
            rows[i] = "FACE_RECONSTRUCTION 1 0 1"
            report = review_cube(rows, face_reconstruction=version)
            self.assertFalse(report["checks"]["quadratic_face_coverage"])
            self.assertFalse(report["passed"])
            with self.assertRaisesRegex(ValueError, "mixed face reconstruction"):
                review_cube(rows, face_reconstruction=version, induction_transport=LOW_DISSIPATION_POINT)

    def test_uploaded_generation_binds_executable_workflow_and_restored_catalog(self):
        def digest(body):
            return hashlib.sha256(body).hexdigest()

        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory)
            stage=base/"inputs"
            stage.mkdir()
            raw=b"original binary"
            program=gzip.compress(raw)
            case=dict(runner=digest(b"runner"),binary=digest(raw))
            piece=b"catalog"
            pieces={"catalog.txt":dict(bytes=len(piece),sha256=digest(piece),parts=[["piece-0",len(piece),digest(piece)]])}
            files={"case.json":json.dumps(case).encode(),"run.py":b"runner","program.gz":program,"reana.yaml":b"spec",
                   "parts.json":json.dumps(pieces).encode(),"piece-0":piece,"mesh-index.json":b"parent","catalog.json":b"receipt"}
            for name,value in files.items():
                (stage/name).write_bytes(value)
            (stage/"catalog.txt").write_bytes(piece)
            uid=str(UUID(int=42))
            inventory=json.dumps(dict(uuid=uid,files={n:dict(bytes=len(b),sha256=digest(b)) for n,b in files.items()})).encode()
            (base/"inputs.json").write_bytes(inventory)
            service=dict(uuid=uid,inputs=digest(inventory),spec=digest(b"spec"))
            verify_uploads(stage,base,service,case)
            (stage/"catalog.txt").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"restored logical input"):
                verify_uploads(stage,base,service,case)
            (stage/"catalog.txt").write_bytes(piece)
            with self.assertRaisesRegex(ValueError,"native executable"):
                verify_uploads(stage,base,service,dict(case,binary="0"*64))
            with self.assertRaisesRegex(ValueError,"input receipt"):
                verify_uploads(stage,base,dict(service,uuid=str(UUID(int=43))),case)
