"""Replay the complete physical family using the acquired workflow records and raw face data."""
import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path

from evaluate import evaluate
from ladders import registered, summarize
from records import require


def sha(body):
    return hashlib.sha256(body).hexdigest()


def review(release, raw):
    require(sha(raw)==release["archive_sha256"],"changed workflow archive")
    expected=registered(release["family"])
    fields={"terminal.json","service.json","reana.yaml","selection.json","result.json","metrics.json",
            "measurements.gz","stdout.txt","stderr.txt"}
    rows={}
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:*") as arc:
        names=arc.getnames()
        require(len(names)==len(set(names)) and set(names)=={f"{k}/{n}" for k in expected for n in fields},
                "original case and artifact inventory")
        for key,args in expected.items():
            def body(name):
                member=arc.getmember(key+"/"+name)
                require(member.isfile(),"regular body")
                return arc.extractfile(member).read()
            selection=json.loads(body("selection.json"))
            terminal=json.loads(body("terminal.json"))
            origin=json.loads(body("service.json"))
            report=json.loads(body("result.json"))
            spec=body("reana.yaml")
            uid=release["uuids"][key]
            require(terminal["status"]=="finished" and terminal["version"]==1 and
                    uid==terminal["id"]==origin["uuid"] and terminal["workflow"]==origin["workflow"] and
                    origin["spec"]==sha(spec),"original terminal and workflow inputs")
            require(selection==report["case"] and selection["arguments"]==args and selection["key"]==key and
                    selection["source"]==release["source"] and selection["protocol"]==release["protocol"] and
                    selection["build_uuid"]==release["build_uuid"] and selection["binary_sha256"]==release["binary_sha256"]
                    and release["selections"][key]==sha(body("selection.json")),"original case selection")
            step,=json.loads(spec)["workflow"]["specification"]["steps"]
            require(step["kubernetes_cpu_request"]==step["kubernetes_cpu_limit"]=="1" and
                    step["kubernetes_memory_limit"]=="4Gi" and
                    set(origin["outputs"])==fields-{"terminal.json","service.json","selection.json","reana.yaml"},
                    "original resources and outputs")
            for filename,receipt in origin["outputs"].items():
                item=body(filename)
                require(receipt=={"bytes":len(item),"sha256":sha(item)} and
                        (filename=="result.json" or report["artifacts"][filename]==sha(item)),
                        "download identity "+key+"/"+filename)
            stream=gzip.decompress(body("measurements.gz"))
            require(sha(stream)==report["raw_sha256"] and len(stream)==report["raw_bytes"],"raw native stream")
            measured=json.loads(body("metrics.json"))
            if report["complete"]:
                require(report["returncode"]==0,"complete native exit")
                actual=evaluate(stream,args)
                require(actual==measured and report["passed"]==actual["passed"],"independently replayed raw measurements")
            else:
                require(report["passed"] is False and measured is None,"failed native attempt")
            rows[key]=dict(uuid=uid,source=selection["source"],protocol=selection["protocol"],build_uuid=selection["build_uuid"],
                           binary_sha256=selection["binary_sha256"],arguments=args,raw_sha256=sha(stream),
                           case_sha256=sha(body("selection.json")),complete=report["complete"],metrics=measured)
    return summarize(release["family"],rows)


if __name__=="__main__":
    release=json.loads(Path("release.json").read_bytes())
    parts=[]
    for name,pin in release["parts"].items():
        part=Path(name).read_bytes()
        require(sha(part)==pin,"changed uploaded archive part "+name)
        parts.append(part)
    result=review(release,b"".join(parts))
    result["release"]=release
    Path("review.json").write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+"\n")
