"""Read the fixed C03 Drift archive. No solver or time integration."""
from pathlib import Path
from itertools import product
import gzip, json, hashlib, struct
import numpy as np
from scipy.ndimage import correlate

root = Path("results/film")
data = root/"input"
ref = Path("tests/reference/m2_c03_recovery/bdeda42e1f")
N = 64
shape = (N,)*3
count = N**3
sha = lambda b: hashlib.sha256(b).hexdigest()
idx = np.arange(count)
xyz = np.column_stack([(idx//N**a % N+.5)/N for a in range(3)])

def shared_curl(A):
    # Regular-grid specialization of bdeda42e1f shared_face.rs and fit/mod.rs.
    # Quadratic around each owner, 2 face rings excluding center.
    offsets = np.array([d for d in product(range(-2,3), repeat=3) if 0 < sum(map(abs,d)) <= 2])
    x,y,z = offsets.T
    X = np.c_[np.ones(len(x)), offsets, .5*offsets**2, x*y,x*z,y*z]
    sw = np.linalg.norm(offsets,axis=1)**-.5
    mapper = np.linalg.pinv(X*sw[:,None])*sw
    b = np.zeros_like(A)
    for k in range(3):
        # Shared face mean at +h/2, tangential variance h²/12.
        e = np.eye(3)[k]
        kernel = np.zeros((7,)*3)
        for side in (-1,1):
            for owner in (0,1):
                basis = np.r_[1,side*(.5-owner)*e,.5*(e/4+(1-e)/12),0,0,0]
                loc = offsets+3+side*owner*e.astype(int)
                kernel[tuple(loc.T)] += side*.5*N*(basis @ mapper)
        kernel[abs(kernel)<1e-12] = 0
        for sign in (-1,1):
            j = (k+sign)%3
            b[...,(k-sign)%3] += sign*correlate(A[...,j],kernel.transpose(2,1,0),mode="wrap")
    return b

def current(B):
    def d(c,k):
        f = B[...,c]
        return (np.roll(f,-1,2-k)-np.roll(f,1,2-k))*(N/2)
    J = np.stack([d(2,1)-d(1,2),d(0,2)-d(2,0),d(1,0)-d(0,1)],axis=-1)
    # Independent circulation order on three periodic 2h by 2h diamonds.
    for i,j,k in ((0,1,2),(1,2,0),(2,0,1)):
        circ = np.zeros(shape)
        ring = [(j,1),(k,1),(j,-1),(k,-1),(j,1)]
        for (u,s),(v,t) in zip(ring,ring[1:]):
            endpoints = np.roll(B,-s,2-u)+np.roll(B,-t,2-v)
            circ += (endpoints[...,v]*t-endpoints[...,u]*s)*(.25*N)
        assert np.max(np.abs(circ-J[...,i]))<1e-11
    return np.linalg.norm(J,axis=-1)

def read_cells(file, receipt, initial):
    digest = hashlib.sha256()
    rows = bytearray()
    start = 2 if initial else 5
    with gzip.open(file,"rb") as f:
        for line in f:
            digest.update(line)
            if line.startswith(b"C03_SNAPSHOT "):
                assert line.split()[1:] == [b"6145",b"262144",b"786432",b"3ff0000000000000"]
            if line.startswith(b"CELL "):
                w = line.split()
                assert int(w[1],16)==(303<<64)+len(rows)//(8*(18 if initial else 24))
                if not initial: assert w[2:5]==[b"0"]*3
                rows.extend(bytes.fromhex(b"".join(w[start:]).decode()))
    assert digest.hexdigest()==receipt["stdout"]
    values = np.frombuffer(rows,">f8").reshape(count,-1)
    assert np.array_equal(values[:,:3],xyz)
    m = 3 if initial else 6
    assert np.all(values[:,m]==1/count)
    assert np.array_equal(values[:,m+1]*count,values[:,m+13])
    return values[:,m+6:m+9].reshape(*shape,3),values[:,m+10:m+13].reshape(*shape,3),values[:,m+13].reshape(shape)

def checkpoint(i,row,prior,binary):
    b = (data/f"checkpoint-{i}.bin").read_bytes()
    marker,first,step,done,stamp,size,digest,parent = row["stderr"].split()
    assert marker=="C03_CHECKPOINT" and parent==prior and int(first)==512*i
    assert len(b)==int(size)==41943621 and sha(b)==row["checkpoint"]==digest
    assert hashlib.sha256(b[:-32]).digest()==b[-32:] and b[104:136].hex()==binary
    assert struct.unpack_from("<3Q",b,32)==(0x4d32433300000016,0x4d32433300000001,0)
    assert b[152:213]==b"openmhd-c03-projected-initial-cartesian-drift-hlld-segment-v1"
    n,t = struct.unpack_from("<Qd",b,253)
    assert n==int(step) and struct.pack(">d",t).hex()==stamp
    assert struct.unpack_from("<d",b,381)==(t,) and struct.unpack_from("<Q",b,501)==(count,)
    assert struct.unpack_from("<10d",b,269)==(0,0,0,1,1,1,5/3,0,0,0)
    ids = np.ndarray((count,2),"<u8",b,509,(160,8))
    assert np.all(ids[:,0]==303) and np.array_equal(ids[:,1],idx)
    cells = np.ndarray((count,20),"<f8",b,509,(160,8))
    assert np.array_equal(cells[:,2:5],xyz) and np.all(cells[:,5:11]==0)
    rho = (cells[:,11]*count).reshape(shape)
    A = cells[:,16:19].reshape(*shape,3)
    return t, n, rho, A

def main():
    key = "vortex-n64-fixed.json.gz"
    record = (ref/key).read_bytes()
    assert sha(record)=="b94d42faa057a29b87cab0221f745a6c307159f3339502799c31af13cb4d53a2"
    evidence = json.loads(gzip.decompress(record))
    run = json.loads((data/"run.json").read_bytes())
    for k in ("commands","segments"): assert run[k]==evidence[k]
    for k,v in evidence["case"].items(): assert run[k]==v
    assert evidence["uuid"]=="29d3aa3c-fb40-4e5b-970c-b8275ca2b85a"
    report = dict(workflow=evidence["uuid"],case=evidence["case"],raw_sha256={},samples=[])
    def save(t,n,rho,B):
        J = current(B)
        assert np.isfinite(B).all() and rho.min()>0 and abs(rho.mean()-(5/3)**2/(4*np.pi))<1e-11
        if n>0: assert all(np.std(np.diff(rho,axis=k))>1e-6 and np.std(np.diff(B,axis=k))>1e-6 for k in range(3))
        sample = dict(t=t,step=n,B_std=B.std(axis=(0,1,2)).tolist(),rho_range=[rho.min(),rho.max()],
                      rho_p=np.percentile(rho,[1,50,99]).tolist(),J_p=np.percentile(J,[50,90,95,98,99,100]).tolist())
        print(n,t,"rho",np.round(sample["rho_p"],3),"J",np.round(sample["J_p"],2),flush=True)
        a = np.concatenate((B,rho[...,None]),axis=3).astype("<f4")
        a.tofile(root/f"s{len(report['samples']):02}.bin")
        sample["render_sha256"]=sha(a.tobytes())
        report["samples"].append(sample)
    A,B,rho = read_cells(data/"initial.gz",run["commands"][0],True)
    err = np.max(abs(shared_curl(A)-B))
    print("Initial reconstruction",err,flush=True)
    assert err<1e-12
    report["initial_max_dB"]=err
    save(0.,0,rho,B)
    prior = "-"
    for i,row in enumerate(run["segments"]):
        t,n,rho,A = checkpoint(i,row,prior,run["binary_sha256"])
        prior = row["checkpoint"]
        report["raw_sha256"][f"checkpoint-{i}.bin"]=prior
        if i==11:
            assert 0<1-t<1e-12
            report["redundant_sample"]=dict(step=n,t=t)
            continue
        B = shared_curl(A)
        if i==12:
            endA,endB,endrho = read_cells(data/"trace.gz",run["commands"][1],False)
            assert np.array_equal(endA,A) and np.array_equal(endrho,rho)
            err = np.max(abs(B-endB))
            print("Endpoint reconstruction",err,flush=True)
            assert err<1e-12 and t==1
            report["endpoint_max_dB"]=err
            B=endB
        save(t,n,rho,B)
    for name in ("run.json","initial.gz","trace.gz"):
        report["raw_sha256"][name]=sha((data/name).read_bytes())
    (root/"evidence.json").write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__": main()
