"""Compare F01 divergence on the native and analytic fields in identical final cells."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from m2b_o02 import norms
from m2c_one_box import MEANS, encode_fields, epoch, positions, shear_velocity
from reduce_evolution import observe


NAMES = ("cell_ls", "face_mean", "face_limited")


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def evaluate(mesh, fields):
    """Independently apply the three registered diagnostics to one or more vector fields.

    Fit the four free linear coefficients by SVD on the actual shared neighbours.
    Computing all right-hand sides together gives each field the same geometry
    and design matrix. Each field has its own component-wise limiter.
    """
    cell, vol = mesh["cell"], mesh["vol"]
    n, count = len(cell), len(fields)
    values = np.asarray(fields, dtype=float)
    need(count > 0 and values.shape == (count,n,3) and np.isfinite(values).all(), "field shape")
    left, right = mesh["left"], mesh["right"]
    owner = np.concatenate((left,right))
    other = np.concatenate((right,left))
    area = np.tile(mesh["area"], 2)
    image = np.concatenate((mesh["image"], -mesh["image"]))
    displacement = (cell[other] - cell[owner]) + image
    arm = np.concatenate((mesh["face"]-cell[left], mesh["face"]-(cell[right]+mesh["image"])))
    face_order = np.argsort(owner, kind="stable")
    ranges = np.searchsorted(owner[face_order], np.arange(n+1))
    trace = np.empty((count,n))
    limited_gradient = np.empty((count,n,3,3))
    limited_count = np.zeros(count, dtype=np.int64)
    for i in range(n):
        idx = face_order[ranges[i]:ranges[i+1]]
        neighbours = other[idx]
        scale = np.cbrt(vol[i])
        design = np.column_stack((np.ones(len(idx)), displacement[idx]/scale))
        sqrt_area = np.sqrt(area[idx])[:,None]
        samples = values[:,neighbours,:].transpose(1,0,2).reshape(len(idx),3*count)
        coefficients, _, rank, _ = np.linalg.lstsq(sqrt_area*design, sqrt_area*(samples-samples[0]), rcond=None)
        need(rank==4, "rank-deficient face-neighbour fit")
        grad = (coefficients[1:]/scale).T.reshape(count,3,3)
        trace[:,i] = np.trace(grad, axis1=1, axis2=2)
        low = np.minimum(values[:,neighbours].min(axis=1),values[:,i])
        high = np.maximum(values[:,neighbours].max(axis=1),values[:,i])
        increment = np.einsum("akd,jd->ajk", grad, arm[idx])
        ratio = np.ones_like(increment)
        np.divide((high-values[:,i])[:,None,:], increment, out=ratio, where=increment>0)
        np.divide((low-values[:,i])[:,None,:], increment, out=ratio, where=increment<0)
        limiter = np.minimum(1.,ratio.min(axis=1))
        need(np.all((0. <= limiter) & (limiter <= 1.)), "component limiter outside [0,1]")
        limited_gradient[:,i] = grad*limiter[:,:,None]
        limited_count += np.sum(limiter < 1.-1e-12, axis=1)

    diagnostics = np.empty((count,n,3))
    diagnostics[:,:,0] = trace
    nf = len(left)
    for j, field in enumerate(values):
        mean = .5*(field[left]+field[right])
        correction = .5*(np.einsum("fkd,fd->fk",limited_gradient[j,left],arm[:nf])
                         + np.einsum("fkd,fd->fk",limited_gradient[j,right],arm[nf:]))
        for k, at_face in enumerate((mean, mean+correction), start=1):
            flux = mesh["area"]*np.einsum("fd,fd->f",mesh["normal"],at_face)
            integrated = np.zeros(n)
            np.add.at(integrated,left,flux)
            np.add.at(integrated,right,-flux)
            diagnostics[j,:,k] = integrated/vol
    need(np.isfinite(diagnostics).all(),"nonfinite independent divergence")
    return diagnostics, limited_count


def diagnose(directory):
    report = json.loads((directory/"result.json").read_bytes())
    selection = report["selection"]
    n, family, motion, mean = (selection[k] for k in ("n","mesh","motion","mean"))
    _, original = observe(directory,n)
    need(original["complete"] and motion=="deforming" and mean=="zero" and n in (8,16,32) and
         selection["protocol"]=="bc35d81047441c6a30054ea16df1834afe43524f","original deformation protocol")
    with np.load(directory/"observations.npz",allow_pickle=False) as raw:
        sites = raw["initial_sites"]
        need(np.array_equal(sites,positions(n,family)),"original registered site words")
        mesh,cov,cvel,_ = epoch(sites,shear_velocity(sites),motion,n,family,report["time"])
        frame = b"M2CFEND1"+encode_fields(mesh,cvel,MEANS[mean],cov)[8:]
        epoch_hash = hashlib.sha256(frame).hexdigest()
        journal = (directory/"trajectory.jsonl").read_bytes().splitlines()
        last = json.loads(journal[-2])
        need(last["target"]==1 and last["response"][0]=="at" and last["input_sha256"]==epoch_hash and
             np.array_equal(raw["centroid"],mesh["cell"]) and np.array_equal(raw["volumes"],mesh["vol"]),
             "regenerated terminal geometry differs from the original accepted native epoch")
        measured = raw["dimensional_divergence"]
        fields = [raw["magnetic"],raw["volume_reference_b"]]
        outputs, limited = evaluate(mesh,fields)

    mismatch = np.max(np.abs(outputs[0]-measured),axis=0)
    # Replay tolerance is solely a check on the independent calculation. The
    # physical ladder continues to use the unmodified native dimensional RMS.
    tolerance = 2e-10 * max(1.,float(np.max(np.abs(fields[0])))) * n
    need(np.all(mismatch<=tolerance),"independent computation disagrees with the native diagnostic")
    def summary(array):
        return {name:norms(array[:,i],mesh["vol"]) for i,name in enumerate(NAMES)}
    return dict(schema="openmhd-f01-divergence-attribution-v1",native_workflow=original["uuid"],
                source=selection["source"],protocol=selection["protocol"],n=n,mesh=family,motion=motion,
                mean=mean,time=report["time"],final_epoch_sha256=epoch_hash,observations=report["artifacts"]["observations.npz"],
                cells=n**3,faces=len(mesh["left"]),replay_max_abs=dict(zip(NAMES,mismatch.tolist())),
                replay_tolerance=tolerance,native=summary(measured),analytic_cell_average=summary(outputs[1]),
                diagnostic_difference=summary(outputs[0]-outputs[1]),limited_components=limited.tolist(),
                total_components_per_field=3*n**3)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path,help="Original F01 case and REANA receipts")
    print(json.dumps(diagnose(parser.parse_args().directory),indent=2,sort_keys=True,allow_nan=False))
