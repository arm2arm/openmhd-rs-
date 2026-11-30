"""Execute one physical F01 crossing with the supplied Rust solver and actual periodic cells."""
import gzip
import hashlib
import json
import math
import os
import subprocess
import traceback
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from m2b_o02 import SCALE, analytical, norms
from m2b_periodic_geometry import cartesian, irregular, irregular_with_ridges
from m2c_shared_face_map import Stream, sha
from m2c_shared_face_spatial import (encode_fields, ordered_polygons, polygon_moments, positions,
                                     surface_quadrature, volume_reference)

FLOW = np.array((1., 0.5, -0.25))
MEANS = {"zero": np.zeros(3), "imposed": np.array((0.3, -0.2, 0.4))}
MESHES = ("regular", "original", "fresh-a", "fresh-b")
MOTIONS = ("fixed", "comoving", "deforming")
COMPACT_DONOR = "compact-curvature-corrected-donor-v1"
QUADRATIC_FACE = "quadratic-face-v1"
COMPACT_UPWIND_POINT = "compact-upwind-point-v1"
BLENDED_UPWIND_POINT = "blended-upwind-point-v1"
LOW_DISSIPATION_POINT = "low-dissipation-point-v1"
SINGLE_TESSELLATION = "single-tessellation-v1"


def transport_profile(selection):
    if "transport" not in selection:
        return [], "openmhd-f01-heun-v1", "openmhd-f01-evolution-v1"
    if selection["transport"] == COMPACT_DONOR:
        return [COMPACT_DONOR], "openmhd-f01-compact-donor-v1", "openmhd-f01-compact-donor-pilot-v1"
    if selection["transport"] == QUADRATIC_FACE:
        profile = "openmhd-f01-quadratic-face-v1"
        return [QUADRATIC_FACE], profile, profile
    if selection["transport"] == COMPACT_UPWIND_POINT:
        profile = "openmhd-f01-compact-upwind-point-v1"
        return [COMPACT_UPWIND_POINT], profile, profile
    if selection["transport"] == BLENDED_UPWIND_POINT:
        profile = "openmhd-f01-blended-upwind-point-v1"
        return [BLENDED_UPWIND_POINT], profile, profile
    if selection["transport"] == LOW_DISSIPATION_POINT:
        profile = "openmhd-f01-low-dissipation-point-v1"
        return [LOW_DISSIPATION_POINT], profile, profile
    raise ValueError("unknown one-box transport profile")


def reuse_epoch_ridges(selection):
    if "geometry" not in selection:
        return False
    if selection["geometry"] == SINGLE_TESSELLATION:
        return True
    raise ValueError("unknown one-box geometry profile")


def check(value, message):
    if not value:
        raise ValueError(message)


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def shear_velocity(initial):
    # The M02 transverse generator speeds, held on their original material IDs.
    return 0.05 * np.sin(math.tau * np.roll(initial, -1, axis=1))


def centroid_rates(mesh, covariance, velocity):
    left, right = mesh["left"], mesh["right"]
    normal = mesh["normal"]
    lsite = mesh["generators"][left]
    rsite = mesh["generators"][right] + mesh["image"]
    delta = velocity[left] - velocity[right]
    distance = np.linalg.norm(rsite-lsite, axis=1)
    arm = mesh["face"] - (lsite+rsite)/2
    normal_speed = np.sum((velocity[left]+velocity[right])*normal,axis=1)/2 + np.sum(delta*arm,axis=1)/distance
    gamma = (delta - np.sum(delta*normal,axis=1)[:,None]*normal) / distance[:,None]
    moment = np.einsum("fij,fj->fi", covariance, gamma)
    cvel = np.zeros_like(velocity)
    for owners,image,sign in ((left,0,1),(right,mesh["image"],-1)):
        local = mesh["face"]-image-mesh["cell"][owners]
        flux = sign * mesh["area"][:,None] * (moment + local*normal_speed[:,None])
        np.add.at(cvel,owners,flux)
    cvel /= mesh["vol"][:,None]
    check(np.isfinite(cvel).all(),"nonfinite S4 centroid velocity")
    return cvel


def epoch(initial, site_velocity, motion, n, family, t, *, reuse_ridges=False):
    # Rigid runs use a translated chart; the world-coordinate shift is kept at output.
    pts = initial + (t*site_velocity if motion=="deforming" else 0)
    cubic = family=="regular" and (motion!="deforming" or t==0)
    # A centre has an initial covering radius <= .65*sqrt(3)/N. The shear
    # and its inverse stretch distances by at most (1+.1*pi*t) and
    # 1/(1-.1*pi*t). At t=1 every possible neighbour has initial distance
    # < 4.32/N. An offset of five is at least (5-.30)/N.
    padding = 4 if motion=="deforming" and t>0 else 2
    if cubic:
        mesh = cartesian(n,pts)
    elif reuse_ridges:
        mesh, vertices, groups = irregular_with_ridges(n,pts,padding)
    else:
        mesh = irregular(n,pts,padding)
    mesh["periodic_padding"] = padding
    if cubic:
        cov = (np.eye(3)[None,:,:]-mesh["normal"][:,:,None]*mesh["normal"][:,None,:])/(12*n*n)
    else:
        quadrature = (polygon_moments(mesh, ordered_polygons(mesh, vertices, groups))
                      if reuse_ridges else surface_quadrature(n,mesh))
        cov = np.empty((len(mesh["area"]),3,3))
        for indices, _, _, _, values in quadrature:
            cov[indices] = values
    if motion=="deforming":
        rates = centroid_rates(mesh,cov,site_velocity)
    else:
        rates = site_velocity
    return mesh,cov,rates,cubic


def native_step_report(proc):
    tokens = proc.stdout.readline().split()
    if not tokens:
        raise RuntimeError("native solver terminated before the stage receipt")
    return tokens


def send(proc, command):
    proc.stdin.write(command+"\n")
    proc.stdin.flush()
    return native_step_report(proc)


@dataclass
class Crossing:
    mesh: dict
    cubic: bool
    points: np.ndarray
    initial_centroids: np.ndarray
    initial_volumes: np.ndarray
    initial_faces: tuple
    initial_a: np.ndarray
    rows: np.ndarray
    gauge: np.ndarray
    clock: float
    dt_min: float
    dt_max: float
    max_mean_error: float
    max_centroid_site_speed_difference: float
    diagnostics: dict
    initial_input_sha256: str


def advance(selection, initial_potential):
    """Advance the supplied centroid potential through the registered one-box flow."""
    arguments, binary_schema, _ = transport_profile(selection)
    reuse_ridges = reuse_epoch_ridges(selection)
    n, family, motion = selection["n"], selection["mesh"], selection["motion"]
    check(n in (8,16,32) and family in MESHES and motion in MOTIONS and selection["threads"]==2,
          "unregistered physical configuration")
    mean = MEANS[selection["mean"]]
    for path,pin in selection["inputs"].items():
        check(sha(path)==pin,"changed workflow input "+path)
    compressed = b"".join(Path(name).read_bytes() for name in selection["binary_parts"])
    binary = gzip.decompress(compressed)
    check(hashlib.sha256(binary).hexdigest()==selection["binary_sha256"],"original release executable")
    exe = Path("field-transport")
    exe.write_bytes(binary)
    exe.chmod(0o700)
    del binary, compressed

    points = positions(n,family)
    w = (shear_velocity(points) if motion=="deforming" else
         np.broadcast_to(FLOW if motion=="comoving" else np.zeros(3),points.shape).copy())
    mesh,cov,cv,cubic = epoch(points,w,motion,n,family,0.,reuse_ridges=reuse_ridges)
    a0 = np.asarray(initial_potential(mesh["cell"]), dtype=np.float64)
    check(a0.shape == (n**3, 3) and np.isfinite(a0).all(), "invalid initial potential")
    initial_centroids = mesh["cell"].copy()
    initial_volumes = mesh["vol"].copy()
    initial_faces = (mesh["left"], mesh["right"], mesh["image"])
    max_cdist = float(np.max(np.abs(cv-w)))
    data = (b"M2CFADV1"+encode_fields(mesh,a0,mean,cov)[8:]+FLOW.astype("<f8").tobytes()*2
            +cv.astype("<f8").tobytes())
    Path("initial.bin").write_bytes(data)
    initial_sha = hashlib.sha256(data).hexdigest()
    del data
    diag = {"epoch_attempts":0, "native_steps":0}
    with Path("native.stderr").open("w") as err, Path("trajectory.jsonl").open("w") as journal:
        proc = subprocess.Popen([str(exe.resolve()),"initial.bin","native.bin","2",*arguments],stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE,stderr=err,text=True,bufsize=1)
        try:
            def log(data):
                journal.write(json.dumps(data,sort_keys=True,allow_nan=False)+"\n")
                journal.flush()
            ready = native_step_report(proc)
            check(len(ready)==2 and ready[0]=="ready","initial native response")
            bound = float(ready[1])
            check(bound>0,"invalid initial bound")
            log({"time":0, "input_sha256":initial_sha,"response":ready,"faces":len(cov)})
            if motion!="deforming":
                result=send(proc,"steady")
                check(result[0]=="at" and float(result[1])==1.,"steady whole crossing")
                log({"command":"steady","response":result})
            else:
                t = 0.
                while t < 1.:
                    target = min(1., t + 0.90*bound)
                    check(t<target and diag["epoch_attempts"]<100000,"stalled deformation clock")
                    mesh,cov,cv,cubic = epoch(points,w,motion,n,family,target,reuse_ridges=reuse_ridges)
                    data=b"M2CFEND1"+encode_fields(mesh,cv,mean,cov)[8:]
                    Path("epoch.tmp").write_bytes(data)
                    os.replace("epoch.tmp","epoch.bin")
                    digest=hashlib.sha256(data).hexdigest()
                    del data
                    response=send(proc,"end "+format(target,".17g"))
                    check(len(response)==3 and response[0] in ("at","retry"),"endpoint reply")
                    diag["epoch_attempts"]+=1
                    log({"from":t,"target":target,"response":response,"input_sha256":digest,
                         "faces":len(cov),"max_centroid_site_speed_difference":float(np.max(np.abs(cv-w)))})
                    bound=float(response[2])
                    check(bound>0,"invalid next bound")
                    if response[0]=="retry":
                        check(float(response[1])==t and bound<target-t,"retry committed or changed no bound")
                    else:
                        check(float(response[1])==target,"accepted wrong time")
                        t=target
                        max_cdist=max(max_cdist,float(np.max(np.abs(cv-w))))
            end=send(proc,"finish")
            check(len(end)==3 and end[0]=="finished" and float(end[2])==1.,"incomplete physical evolution")
            diag["native_steps"]=int(end[1])
            log({"command":"finish","response":end})
            proc.stdin.close()
            check(proc.wait(timeout=30)==0,"native return code")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
            if not proc.stdin.closed:
                proc.stdin.close()

    actual = Stream("native.bin")
    check(actual.label()==binary_schema and actual.count()==n**3,"native output schema")
    steps = actual.count()
    clock,dt_min,dt_max,mean_error = actual.array(4)
    gauge = actual.array(3)
    rows = actual.array(16*n**3).reshape(-1,16)
    check(not actual.reader.read(1) and np.isfinite(rows).all() and np.isfinite(gauge).all() and
          math.isfinite(mean_error) and clock==1. and
          steps==diag["native_steps"] and 0<dt_min<=dt_max<=1.,"native endpoint counts")
    center = mesh["cell"]+(FLOW if motion=="comoving" else 0)
    volumes=mesh["vol"]
    check(np.array_equal(center,rows[:,:3]) and np.array_equal(volumes,rows[:,3]),"endpoint geometry words")
    return Crossing(mesh, cubic, points, initial_centroids, initial_volumes, initial_faces,
                    a0, rows, gauge, clock, dt_min, dt_max, mean_error, max_cdist, diag, initial_sha)


def execute(selection):
    _, _, report_schema = transport_profile(selection)
    n, family, motion = selection["n"], selection["mesh"], selection["motion"]
    mean = MEANS[selection["mean"]]
    crossing = advance(selection, lambda centers: analytical(centers)[0])
    mesh, cubic, rows = crossing.mesh, crossing.cubic, crossing.rows
    center, volumes = rows[:,:3], rows[:,3]
    a0, points = crossing.initial_a, crossing.points
    initial_centroids, initial_volumes = crossing.initial_centroids, crossing.initial_volumes
    diag, gauge, mean_error = crossing.diagnostics, crossing.gauge, crossing.max_mean_error
    max_cdist, initial_sha = crossing.max_centroid_site_speed_difference, crossing.initial_input_sha256
    clock, dt_min, dt_max = crossing.clock, crossing.dt_min, crossing.dt_max
    steps = diag["native_steps"]
    # The reference is evaluated only after the native endpoint has been written.
    shift = FLOW if motion!="comoving" else np.zeros(3)
    _, harmonic,bound16,gap12 = volume_reference(mesh,n,"regular" if cubic else family if family!="regular" else "sheared",shift)
    a, b0, b, div = (rows[:,4:7],rows[:,7:10],rows[:,10:13],rows[:,13:16])
    a_ref=analytical(center-FLOW)[0]
    b_ref = harmonic+mean
    error = np.linalg.norm(b-b_ref,axis=1)
    scale = float(np.average(np.linalg.norm(harmonic,axis=1),weights=volumes))
    check(scale>0 and math.isfinite(scale),"nonzero harmonic reference scale")
    normalized_l1 = float(np.average(error,weights=volumes)/scale)
    a_drift = float(np.max(np.abs(a-a0)))
    b_drift = float(np.max(np.abs(b-b0)))
    gauge_error = float(np.max(np.abs(gauge-np.cross(FLOW,mean))))
    divs = {label:norms(div[:,k],volumes) for k,label in enumerate(("cell_ls","face_mean","face_limited"))}
    def signed_mean(field, vol):
        total=math.fsum(vol)
        return [math.fsum(v*x for v,x in zip(vol,field[:,i]))/total-float(mean[i]) for i in range(3)]

    initial_mean=signed_mean(b0,initial_volumes)
    final_mean=signed_mean(b,volumes)
    checks = {"compensated_endpoint_means":max(map(abs,initial_mean+final_mean))/SCALE<=1e-9,
              "reference_enclosure":float(bound16)<=1e-5 and float(gap12)<=1e-5,
              "all_stage_mean":float(mean_error)/SCALE<=1e-9,
              "uniform_gauge":gauge_error<=1e-10}
    if motion=="comoving":
        checks["discrete_a_drift"] = a_drift<=1e-10
        checks["discrete_b_drift"] = b_drift<=1e-10
    elif n==32:
        checks["finest_l1"] = normalized_l1<=0.1
    if motion=="deforming":
        checks["differential_motion"] = max_cdist>0 and not np.array_equal(initial_centroids,center)
    np.savez_compressed("observations.npz",initial_sites=points,initial_centroids=initial_centroids,initial_volumes=initial_volumes,
                        centroid=center,volumes=volumes,initial_a=a0,potential=a,point_reference_a=a_ref,
                        initial_discrete_b=b0,magnetic=b,volume_reference_b=b_ref,dimensional_divergence=div)
    return dict(schema=report_schema,selection=selection,complete=True,passed=all(checks.values()),
                checks=checks,steps=steps,time=float(clock),min_dt=float(dt_min),max_dt=float(dt_max),
                normalized_b_l1=normalized_l1,dimensional_b_l1=float(np.average(error,weights=volumes)),
                reduced_a_l1=float(np.average(np.linalg.norm(a-a_ref,axis=1),weights=volumes)),
                gauge_error=gauge_error,initial_signed_mean_error=initial_mean,final_signed_mean_error=final_mean,divergence=divs,max_discrete_a_change=a_drift,max_discrete_b_change=b_drift,
                max_component_mean_error_over_initial_scale=float(mean_error)/SCALE,
                max_centroid_site_speed_difference=max_cdist,reference_bound=float(bound16),
                reference_degree12_difference=float(gap12),diagnostics=diag,initial_input_sha256=initial_sha,
                native_output_sha256=sha("native.bin"))


def run_workflow(run, schema, extra_artifacts=()):
    selection = json.loads(Path("selection.json").read_bytes())
    try:
        if schema == "openmhd-f01-evolution-v1":
            schema = "openmhd-f01-unknown-transport"
            _, _, schema = transport_profile(selection)
        result = run(selection)
    except Exception as exc:
        result = dict(schema=schema,selection=selection,complete=False,passed=False,
                      error=type(exc).__name__,detail=str(exc),traceback=traceback.format_exc())
    for path in ("trajectory.jsonl","native.stderr",*extra_artifacts):
        Path(path).touch(exist_ok=True)
    if not Path("observations.npz").exists():
        np.savez_compressed("observations.npz")
    result["artifacts"]={path:sha(path) for path in ("trajectory.jsonl","native.stderr","observations.npz",*extra_artifacts)}
    write_json("result.json",result)


def main():
    run_workflow(execute, "openmhd-f01-evolution-v1")


if __name__=="__main__":
    main()
