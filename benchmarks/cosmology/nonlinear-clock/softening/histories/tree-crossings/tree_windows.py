"""Generate s2 controls, matched trees and second-interval replays."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"link-traces"
sys.path.insert(0,str(HERE.parent/"crossing-restart"))
from windows import prior
from stage import encode
from tree_case import normalized


TREES = {"open":0.0, "tight":0.15, "quad":0.30}


def plans(resume=False):
    if not resume:
        p,r,d = prior(HERE.parent/"crossing-restart","continuous.json","s2-full")
        _,m,b = prior(HERE.parent/"crossing-clock","baselines.json","s2-refresh")
        for key in ["plain","direct",*TREES,"plainquad"]:
            hold = not key.startswith("plain")
            theta = TREES.get(key,0.3 if key=="plainquad" else None)
            command = p["command"].copy()
            if not hold:
                del command[8:10]
            originals = {"particles-0000.csv":p["initial"]}
            logs = {}
            if theta is not None:
                command[3:5] = ["--treepm-quadrupole","0.02",str(theta),"--tree-lanes","4"]
            else:
                files = r["files"] if hold else m["files"]
                originals.update({"configuration.txt":files["configuration.txt"],
                                  "particles-0001.csv":r["files"]["particles-0001.csv"],
                                  "particles-0002.csv":files["particles-0002.csv" if hold else "particles-0001.csv"]})
                if hold:
                    for name in ("clock-0001.bin","clock-0002.bin"):
                        originals[name] = files[name]
                logs = normalized(d if hold else b,1,2)
            yield key,dict(key=key,command=command,scales=p["scales"][:3],originals=originals,
                           hold=hold,theta=theta,selected=p["selected"],packed=p["packed"],
                           packet=p["packet"],initial=p["initial"],expected_logs=logs)
    else:
        for tag in TREES:
            p,r,d = prior(HERE,"continuous.json",tag)
            command = p["command"]
            i = command.index("--trace-ids")
            command[i:i] = ["--resume-clock","resume.bin"]
            command[-4] = str(p["scales"][1])
            files = r["files"]
            originals = {"configuration.txt":files["configuration.txt"],
                         "particles-0000.csv":files["particles-0001.csv"],
                         "particles-0001.csv":files["particles-0002.csv"],
                         "clock-0001.bin":files["clock-0002.bin"]}
            key = tag+"-resume"
            yield key,dict(key=key,command=command,scales=p["scales"][1:],originals=originals,
                           hold=True,theta=p["theta"],selected=p["selected"],packed=r["restart"],
                           packet=tag+"-restart.bin",initial=files["particles-0001.csv"],
                           resume=files["clock-0001.bin"],expected_logs=normalized(d,2,2))


if __name__=="__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True,exist_ok=True)
    for name,plan in plans("--resume" in sys.argv[2:]):
        with (folder/(name+".json")).open("xb") as f:
            f.write(encode(plan))
