"""Verify the full 108-case area packet against the original transient geometry archive."""
import argparse
from collections import defaultdict
from fractions import Fraction as F
import hashlib
import json
from itertools import permutations, product
import math
from pathlib import Path
import tarfile


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def verification(directory, originals):
    index=json.loads((directory/"index.json").read_bytes())
    original=json.loads((originals/"index.json").read_bytes())
    packet=directory/"evidence.tar.gz"
    previous=originals/"evidence.tar.gz"
    check(digest(packet.read_bytes())==index["sha256"] and packet.stat().st_size==index["bytes"],"area archive")
    check(digest(previous.read_bytes())==index["original_archive"]==original["archive_sha256"],"original archive")
    check(set(index["cases"])==set(original["cases"]) and len(index["cases"])==108, "original complete inventory")
    sample={}; groups=defaultdict(list); old_ids=set(); new_ids=set(); max_rel=F(0);max_roots=F(0)
    observed_controls=set()
    with tarfile.open(packet) as ar,tarfile.open(previous) as obs:
        expected=set()
        scopes={"import",*index["controls"],*index["cases"]}
        for key in scopes:
            files={"reana.yaml","terminal.json","service.json","witness.json","job.json","job.log"}
            if key in index["cases"]:
                files.add("area.json")
            expected.update(key+"/"+f for f in files)
        check(len(index["controls"])==5 and set(ar.getnames())==expected and len(ar.getmembers())==len(expected)==index["files"]
              and all(m.isfile() for m in ar),"complete original workflow artifacts")
        preflight=json.load(ar.extractfile("import/job.json"))
        selectors=preflight["selectors"]
        check(len(set(selectors))==len(selectors)==5 and len(preflight["source_files"])==4,
              "registered source and control inventory")
        for key in sorted(scopes):
            grab=lambda name: ar.extractfile(key+"/"+name).read()
            job=json.loads(grab("job.json"));svc=json.loads(grab("service.json"));term=json.loads(grab("terminal.json"))
            uid=term["id"]
            check(term["status"]=="finished" and term["version"]==1 and uid==svc["uuid"] and uid not in new_ids
                  and term["workflow"]==svc["workflow"] and svc["spec"]==digest(grab("reana.yaml")),"unique terminal workflow "+key)
            new_ids.add(uid)
            witness=json.loads(grab("witness.json"))
            check(witness["job"]==job and witness["passed"] is True and job["source"]==index["source"]
                  and job["source_files"]==preflight["source_files"] and job["selectors"]==selectors
                  and witness["log_sha256"]==digest(grab("job.log")),"workflow evidence "+key)
            for name in ("job.log","witness.json")+(("area.json",) if key in index["cases"] else ()):
                raw=grab(name)
                check(svc["outputs"][name]=={"sha256":digest(raw),"bytes":len(raw)},key+" output "+name)
            if key=="import":
                check(uid==index["preflight"] and job["role"]=="import" and job["parent"] is None and
                      witness["paths_compiled"]==4 and witness["methods_executed"]==0,"import-only prerequisite")
                continue
            check(job["parent"]==index["preflight"],"original preflight parent")
            if key in index["controls"]:
                check(job["role"]=="test" and uid==index["controls"][key] and witness["methods_executed"]==1
                      and all(witness[x]==0 for x in ["failures","errors","skipped","expected_failures","unexpected_successes"])
                      and job["selector"] in job["selectors"] and job["selector"] in grab("job.log").decode(),"direct control")
                observed_controls.add(job["selector"])
                continue
            old=lambda name: obs.extractfile(key+"/"+name).read()
            raw=grab("area.json");area=json.loads(raw);r=index["cases"][key]
            ot=json.loads(old("terminal.json"));os=json.loads(old("result.json"));orig=original["cases"][key]
            check(ot["status"]=="finished" and ot["version"]==1 and ot["id"]==os["uuid"]==job["original_workflow"]
                  ==r["original_uuid"] and ot["id"] not in old_ids and os==orig["workflow"],"source workflow "+key)
            old_ids.add(ot["id"])
            check(job["role"]=="area" and uid==r["uuid"] and witness["methods_executed"]==0 and
                  area["schema"]=="s20-de-time-integrated-area-v1" and digest(raw)==r["sha256"]==witness["area_sha256"],"physical output "+key)
            for name,field in [("literal.json","payload_sha256"),("certificate.json","presence_certificate_sha256")]:
                data=old(name)
                check(digest(data)==os["outputs"][name]["sha256"]==job["original_outputs"][name]==area[field] and
                      len(data)==os["outputs"][name]["bytes"],name)
            p=json.loads(old("literal.json"));cert=json.loads(old("certificate.json"))
            key3=(p["periodic"],p["epsilon_exponent"],p["centre_shift_1024"])
            axis=tuple(p["permutation"])
            check(r["case"]==job["parameters"]==orig["case"]
                  and all(r["case"][k]==p[k] for k in ("periodic","epsilon_exponent","centre_shift_1024","permutation"))
                  and area["pair"]==cert["pair"] and area["image"]==cert["image"]
                  and area["outside_event_area"]=="0" and area["squared_distance_enclosure_bits"]==384,"face and input parameters")
            check([v["subintervals"] for v in area["levels"]]==[32,64,128],"registered quadrature levels")
            brackets=[tuple(map(F,v["exposure"])) for v in area["levels"]]
            lo,hi=map(F,area["area_time"])
            check(lo==max(a for a,b in brackets) and hi==min(b for a,b in brackets) and 0<lo<=hi
                  and all(0<a<=b for a,b in brackets) and all(d-c<=b-a for (a,b),(c,d) in zip(brackets,brackets[1:]))
                  and brackets[-1][1]-brackets[-1][0]<=brackets[-1][0]/1000,"positive finest enclosure")
            rel=(hi-lo)/lo;root=F(area["root_contribution_upper"])/lo
            check(rel==F(area["relative_interval_width"])==F(r["relative_interval_width"])<=F(1,1000) and
                  0<=root==F(area["root_relative_upper"])==F(r["root_relative_upper"])<=F(1,10000)
                  and r["area_time"]==area["area_time"],"relative area and root bounds")
            max_rel=max(max_rel,rel);max_roots=max(max_roots,root)
            check(key3+(axis,) not in sample,"duplicate physical parameter tuple")
            sample[key3+(axis,)]=(lo,hi)
            groups[key3].append((axis,lo,hi))
    check(observed_controls==set(selectors),"exact five independently passing controls")
    check(len(new_ids)==114 and len(old_ids)==108 and not new_ids&old_ids,"distinct original generations")
    designs=set(product([False,True],[9,16,28],[-1,0,1]))
    check(set(groups)==designs,"domain, depth and shift factorial")
    for rows in groups.values():
        check({p for p,lo,hi in rows}==set(permutations(range(3))) and len({(lo,hi) for p,lo,hi in rows})==1,
              "rigid permutation invariance")
    exponents=[]
    for periodic,shift in product([False,True],[-1,0,1]):
        bands=[sample[periodic,e,shift,(0,1,2)] for e in (9,16,28)]
        for (a,b),(c,d),delta in zip(bands,bands[1:],(7,12)):
            check(a>d>0,"strict decline of integrated area with event depth")
            exponents.append(math.log2(float((a+b)/(c+d)))/delta)
    return dict(schema="s20-area-family-review-v1",source=index["source"],cases=len(old_ids),
                direct_controls=len(index["controls"]),unique_derived_workflows=len(new_ids),
                permutation_groups=len(groups),max_relative_interval_width=float(max_rel),
                max_relative_root_contribution=float(max_roots),effective_depth_powers=[min(exponents),max(exponents)],
                global_physical_bounds=[float(min(a for a,b in sample.values())),float(max(b for a,b in sample.values()))],
                passed=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("originals",type=Path)
    p.add_argument("summary",type=Path)
    a=p.parse_args()
    a.summary.write_text(json.dumps(verification(a.directory,a.originals),sort_keys=True,indent=2,allow_nan=False)+"\n")
