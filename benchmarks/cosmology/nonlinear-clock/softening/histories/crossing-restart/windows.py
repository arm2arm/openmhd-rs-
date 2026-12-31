"""Freeze four PM steps on the original inputs and derive each three-step continuation."""
import csv
import gzip
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"link-traces"
CLOCK = HERE.parent/"crossing-clock"
sys.path.insert(0,str(OLD))
from packet import digest, require
from stage import encode
from measure_restart import normalized


def prior(folder,name,key):
    job = json.loads((folder/name).read_bytes())[key]
    report = json.loads(job["progress"])
    packet = (folder/"traces"/(key+".json.gz")).read_bytes()
    require(digest(packet)==report["trace"],"previous trajectory")
    return job["plan"],report,json.loads(gzip.decompress(packet))


def plans(resume=False):
    for epoch in ("s1","s2"):
        if not resume:
            p,r,d = prior(CLOCK,"interventions.json",epoch+"-both")
            _,m,_ = prior(HERE.parent/"approaches","baselines.json",epoch+"-refresh")
            a1 = float(next(csv.DictReader(d["block_timesteps.csv"].splitlines()))["scale_end"])
            scales = [p["start"],a1,p["end"]]
            for _ in range(2):
                scales.append(math.exp(math.log(scales[-1])+.00125))
            command = p["command"]
            command.insert(9,"--save-clock")
            originals = {"configuration.txt":r["files"]["configuration.txt"],
                         "particles-0000.csv":p["initial"],"particles-0001.csv":m["midpoint"],
                         "particles-0002.csv":r["files"]["particles-0001.csv"]}
            key = epoch+"-full"
            yield key,dict(key=key,command=command,scales=scales,originals=originals,
                           selected=p["selected"],packed=p["packed"],packet=p["packet"],
                           initial=p["initial"],expected_logs=normalized(d,1,2))
        else:
            p,r,d = prior(HERE,"continuous.json",epoch+"-full")
            command = p["command"]
            command[10:10] = ["--resume-clock","resume.bin"]
            command[-4] = str(p["scales"][1])
            files = r["files"]
            originals = {"configuration.txt":files["configuration.txt"]}
            for i in range(4):
                originals[f"particles-{i:04}.csv"] = files[f"particles-{i+1:04}.csv"]
                if i:
                    originals[f"clock-{i:04}.bin"] = files[f"clock-{i+1:04}.bin"]
            key = epoch+"-resume"
            yield key,dict(key=key,command=command,scales=p["scales"][1:],originals=originals,
                           selected=p["selected"],packed=r["restart"],packet=epoch+"-restart.bin",
                           initial=files["particles-0001.csv"],resume=files["clock-0001.bin"],
                           expected_logs=normalized(d,2,4))


if __name__=="__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True,exist_ok=True)
    for name,plan in plans("--resume" in sys.argv[2:]):
        with (folder/(name+".json")).open("xb") as f:
            f.write(encode(plan))
