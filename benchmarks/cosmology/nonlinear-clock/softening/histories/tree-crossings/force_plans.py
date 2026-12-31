"""Cross the two force models with both observed position catalogues."""
import json
from pathlib import Path
import sys
from tree_windows import prior, HERE, encode
from tree_case import PARTICLES
from packet import digest, require

MODELS = ("direct","quad")


def specifications(source=None):
    for state in MODELS:
        plan,report,_ = prior(HERE,"continuous.json",state)
        if source:
            raw = (source/state/"restart.bin").read_bytes()
            require(digest(raw)==report["restart"],"midpoint transfer")
            packet = raw[:PARTICLES]
        for model in MODELS:
            cmd = prior(HERE,"continuous.json",model)[0]["command"]
            cmd = cmd[:cmd.index("--block-step")]+["--initial-forces"]+cmd[-10:-4]
            cmd += [str(plan["scales"][1]),"0","0","0"]
            require(cmd[-10]=="initial.csv","input")
            key = state+"-"+model
            config = dict(key=key,command=cmd,scales=plan["scales"][1:],
                          initial=report["files"]["particles-0001.csv"],packet=state+".bin")
            if source:
                config["packed"] = digest(packet)
            yield key,config,packet if source else None


if __name__=="__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True,parents=True)
    for k,c,p in specifications(Path(sys.argv[2])):
        (folder/(k+".json")).write_bytes(encode(c))
        (folder/c["packet"]).write_bytes(p)
