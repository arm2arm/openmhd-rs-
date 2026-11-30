"""Separate transport and spatial-curl errors using the original F01 executable and final cell geometry."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from divergence_attribution import endpoint_geometry, need
from m2c_one_box import FLOW, Stream, analytical, encode_fields
from reduce_evolution import observe


def sha(data):
    return hashlib.sha256(data).hexdigest()


def projected_error(vol, reference, evolved, from_exact, from_error):
    """L1 magnitudes and signed L2 cross term on the full mesh. The mean field is zero."""
    need(vol.ndim==1 and len(vol)>0 and np.isfinite(vol).all() and np.all(vol>0), "positive volume weights")
    arrays = (reference,evolved,from_exact,from_error)
    need(all(v.shape==(len(vol),3) and np.isfinite(v).all() for v in arrays), "finite complete vector fields")
    weight = vol/vol.sum()
    def dot(a,b):
        return float(np.sum(weight*np.einsum("ij,ij->i",a,b)))
    def l1(a):
        return float(np.sum(weight*np.linalg.norm(a,axis=1)))
    e2 = dot(reference,reference)
    amplitude = l1(reference)
    need(e2>0 and amplitude>0, "nonzero analytic harmonic")
    total = evolved-reference
    spatial = from_exact-reference
    transport = from_error
    residual = total-(spatial+transport)
    gain = dot(evolved,reference)/e2
    return dict(relative_l1={name:l1(v)/amplitude for name,v in
                             (("total",total),("spatial_curl",spatial),("transported_potential",transport))},
                relative_squared_l2_total=dot(total,total)/e2,
                relative_squared_l2_terms=dict(spatial=dot(spatial,spatial)/e2,transport=dot(transport,transport)/e2,
                                               cross=2*dot(spatial,transport)/e2),
                maximum_superposition_residual=float(np.max(np.abs(residual))),
                field_projection_gain=gain,relative_l2_orthogonal_shape_error=float(np.sqrt(dot(evolved-gain*reference,evolved-gain*reference)/e2)),
                magnetic_energy_over_reference=dot(evolved,evolved)/e2)


def apply_curl(root, executable, kind, mesh, cov, potential):
    # With zero flow and zero centroid velocity, the first magnetic field is the
    # native curl evaluated before any timestep. The executable emits it after
    # processing steady/finish. Check the saved state to confirm zero transport.
    n = len(potential)
    zero = np.zeros(3)
    packed = b"M2CFADV1"+encode_fields(mesh,potential,zero,cov)[8:]+bytes(8*(6+3*n))
    source, target = root/(kind+".bin"), root/(kind+".out")
    source.write_bytes(packed)
    cmd = [str(executable),str(source),str(target),"2"]
    proc = subprocess.run(cmd,input=b"steady\nfinish\n",capture_output=True,timeout=330)
    commands = proc.stdout.decode("ascii").splitlines()
    need(proc.returncode==0 and len(commands)==3 and commands[0].split()==["ready","inf"]
         and commands[1].split()[0]=="at" and commands[2].split()[0]=="finished",kind+" native curl call")
    stream = Stream(target)
    need(stream.label()=="openmhd-f01-heun-v1" and stream.count()==n and stream.count()==1,kind+" native header")
    clock,dtmin,dtmax,_ = stream.array(4)
    need(clock==dtmin==dtmax==1. and np.all(stream.array(3)==0.),kind+" stationary gauge and interval")
    rows=stream.array(16*n).reshape(n,16)
    need(not stream.reader.read(1) and np.isfinite(rows).all() and np.array_equal(rows[:,:3],mesh["cell"]) and
         np.array_equal(rows[:,3],mesh["vol"]) and np.array_equal(rows[:,4:7],potential)
         and np.array_equal(rows[:,7:10],rows[:,10:13]),kind+" stationary input/output identity")
    return rows[:,7:10].copy(),dict(input_sha256=sha(packed),output_sha256=sha(target.read_bytes()),
                                   stdout=commands,stderr=proc.stderr.decode("utf-8",errors="replace"),returncode=proc.returncode)


def split(directory,output):
    report=json.loads((directory/"result.json").read_bytes())
    selection=report["selection"]
    _,original=observe(directory,selection["n"])
    need(original["complete"] and selection["mean"]=="zero" and selection["protocol"]=="bc35d81047441c6a30054ea16df1834afe43524f",
         "released original exclusive zero-background F01 case")
    chunks=[]
    for name in selection["binary_parts"]:
        need(name==Path(name).name,"flat original executable part")
        body=(directory/name).read_bytes()
        need(sha(body)==selection["inputs"][name],"original uploaded executable part")
        chunks.append(body)
    program=gzip.decompress(b"".join(chunks))
    need(sha(program)==selection["binary_sha256"],"exact original F01 binary")
    journal=[json.loads(v) for v in (directory/"trajectory.jsonl").read_bytes().splitlines()]
    with np.load(directory/"observations.npz",allow_pickle=False) as raw:
        mesh,cov,shift,origin=endpoint_geometry(raw["initial_sites"],selection,journal)
        center=mesh["cell"]+shift
        need(np.array_equal(center,raw["centroid"]) and np.array_equal(mesh["vol"],raw["volumes"]),"actual endpoint geometry")
        exact=analytical(center-FLOW)[0]
        actual=raw["potential"]
        need(np.array_equal(exact,raw["point_reference_a"]),"registered translated point potential")
        inputs={"actual":actual,"exact":exact,"difference":actual-exact}
        curls,receipts={},{}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            exe=root/"f01";exe.write_bytes(program);exe.chmod(0o700)
            for kind,v in inputs.items():
                curls[kind],receipts[kind]=apply_curl(root,exe,kind,mesh,cov,v)
        need(np.array_equal(curls["actual"],raw["magnetic"]),"replayed curl must reproduce every original native field value")
        r=projected_error(mesh["vol"],raw["volume_reference_b"],curls["actual"],curls["exact"],curls["difference"])
        raw_scale=max(1.,float(np.max(np.abs(raw["volume_reference_b"]))))
        bound=256*np.finfo(float).eps*raw_scale*selection["n"]
        need(r["maximum_superposition_residual"]<=bound and
             abs(r["relative_l1"]["total"]-original["relative_l1"])<=1e-12,"curl superposition or original error")
        np.savez_compressed(output,**curls)
    return dict(schema="openmhd-f01-curl-error-split-v1",native=original["uuid"],n=selection["n"],mesh=selection["mesh"],
                motion=selection["motion"],time=1.,before_first_step=True,binary_sha256=sha(program),
                observations_sha256=report["artifacts"]["observations.npz"],geometry_input=origin,
                measurements=r,superposition_roundoff_check=bound,applications=receipts,arrays_sha256=sha(output.read_bytes()))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path);parser.add_argument("output",type=Path)
    args=parser.parse_args()
    print(json.dumps(split(args.directory,args.output),indent=2,sort_keys=True,allow_nan=False))
