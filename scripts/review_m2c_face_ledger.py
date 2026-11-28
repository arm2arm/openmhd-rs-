"""Replay the smooth Heun flux-ledger controls from their retained native outputs."""

import argparse
import gzip
import hashlib
import json
import re
import tarfile
from pathlib import Path


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def verify(directory):
    index = json.loads((directory / "results.json").read_bytes())
    packet = directory / "controls.tar.gz"
    receipts = directory / "inputs.tar.gz"
    need(sha(packet.read_bytes()) == index["archive_sha256"], "control archive digest")
    with tarfile.open(packet) as ar, tarfile.open(receipts) as inputs:
        expected = set(index["members"])
        need(
            len(ar.getmembers()) == len(expected)
            and set(ar.getnames()) == expected
            and all(m.isfile() for m in ar),
            "closed control packet",
        )

        def body(name):
            b = ar.extractfile(name).read()
            need(sha(b) == index["members"][name], name)
            return b

        def doc(name):
            return json.loads(body(name))

        source = index["source"]
        m = doc("build/build.json")
        t = doc("build/terminal.json")
        svc = doc("build/service.json")
        snap = doc("build/snapshot.json")
        need(
            t["status"] == "finished"
            and t["version"] == 1
            and t["id"] == index["parent"] == svc["uuid"]
            and t["workflow"] == svc["workflow"]
            and m["source"] == source == snap["source_revision"],
            "original build",
        )
        need(
            m["runtime"] == sha(body("build/runtime.json"))
            and svc["outputs"]["outputs/smooth/build.json"]["sha256"]
            == sha(body("build/build.json")),
            "build and runtime",
        )
        need(
            len(m["commands"]) == 4
            and all(
                c["returncode"] == 0
                and c["sha256"] == sha(body(f"build/build-{i}.log"))
                for i, c in enumerate(m["commands"])
            ),
            "format, strict Clippy, build and discovery",
        )
        rows = doc("selections.json")
        catalog = {
            (name, k) for name, v in m["programs"].items() for k in v["selectors"]
        }
        need(
            len(rows) == len(catalog) == 28
            and {(r["program"], r["selector"]) for r in rows} == catalog
            and sum("ledger::" in r["selector"] for r in rows) == 7,
            "complete discovered 21 old plus seven new tests",
        )
        need(
            set(inputs.getnames())
            == {r["key"] + "/" + n for r in rows for n in ("inputs.json", "reana.yaml")}
            and len(inputs.getmembers()) == 56
            and all(m.isfile() for m in inputs),
            "56 original input and workflow records",
        )
        metrics = {}
        uids = {t["id"]}
        for r in rows:
            k = r["key"]
            sel = r["selector"]
            p = doc(k + "/plan.json")
            case = p["case"]
            v = doc(k + "/native.json")
            svc = doc(k + "/service.json")
            terminal = doc(k + "/terminal.json")
            raw = gzip.decompress(body(k + "/stdout.gz"))
            z = body(k + "/stdout.gz")
            receipt = inputs.extractfile(k + "/inputs.json").read()
            pins = json.loads(receipt)
            spec = inputs.extractfile(k + "/reana.yaml").read()
            need(
                terminal["id"] == r["uuid"] == svc["uuid"] == pins["uuid"]
                and r["uuid"] not in uids
                and terminal["version"] == 1
                and terminal["status"] == "finished"
                and terminal["name"] == p["name"]
                and terminal["workflow"] == svc["workflow"],
                sel + " original workflow",
            )
            uids.add(r["uuid"])
            program = m["programs"][r["program"]]
            need(
                sha(receipt) == svc["inputs"]
                and sha(spec) == svc["spec"] == p["release"]["workflow_sha256"]
                and pins["files"]["reana.yaml"]["sha256"] == sha(spec)
                and {
                    n: a["sha256"]
                    for n, a in pins["files"].items()
                    if n != "reana.yaml"
                }
                == p["release"]["inputs"],
                sel + " actual uploaded inputs",
            )
            need(
                case == v["case"]
                and case["args"] == ["--exact", sel, "--nocapture", "--test-threads=1"]
                and case["source"] == case["protocol"] == source
                and case["build"] == index["parent"]
                and case["binary"] == program["sha256"]
                and pins["files"]["program.gz"]["sha256"]
                == program["compressed_sha256"]
                and pins["files"]["run.py"]["sha256"]
                == case["runner"]
                == snap["source_sha256"]["reana/m2c_spatial_case.py"],
                sel + " exact binary, runner and leaf",
            )
            need(
                set(svc["outputs"]) == {"result.json", "stderr.txt"}
                and svc["outputs"]["result.json"]["sha256"]
                == sha(body(k + "/native.json"))
                and svc["outputs"]["stderr.txt"]["sha256"]
                == v["stderr_sha256"]
                == sha(body(k + "/stderr.txt"))
                and v["returncode"] == 0
                and v["timed_out"] is False
                and v["parts"]
                == {"stdout.part0000": {"bytes": len(z), "sha256": sha(z)}}
                and r["raw_sha256"] == v["stdout_sha256"] == sha(raw)
                and v["native_stdout_bytes"] == len(raw),
                sel + " actual original outcome",
            )
            txt = raw.decode()
            need(
                txt.count("running 1 test\n") == 1
                and txt.count(f"test {sel} ... ") == 1
                and txt.count("test result: ok. 1 passed; 0 failed; 0 ignored;") == 1,
                sel + " printed result",
            )
            for tag in ("MASS_RATES", "GCL", "ACTIVE_BUDGET"):
                for match in re.finditer(r"\b" + tag + r" ([^\n]+)", txt):
                    metrics.setdefault(tag, []).append(
                        {
                            n: float(v)
                            for n, v in (entry.split("=") for entry in match[1].split())
                        }
                    )
        need(
            metrics == index["metrics"]
            and len(uids) == 29
            and index["passed"] == 28
            and index["new"] == 7,
            "all 29 original identities and raw diagnostics",
        )
        (mass,) = metrics["MASS_RATES"]
        (gcl,) = metrics["GCL"]
        steps = metrics["ACTIVE_BUDGET"]
        need(
            mass["faces"] == 81
            and 0 < mass["periodic"] <= 81
            and 0 < mass["varying"] <= 81
            and 0 <= mass["max_error"] <= 3e-13
            and gcl["max_swept_volume_correction"] > 1e-13,
            "analytic moving planes and measured nonzero correction",
        )
        need(
            [s["t"] for s in steps] == [1 / 512, 3 / 1024]
            and all(
                s["faces"] == 81
                and 0 < s["varying_induction"] <= 81
                and 0 <= s["max_error"] <= 5e-14
                for s in steps
            ),
            "two consecutive nonuniform steps",
        )
    return {
        "schema": "m2c-face-ledger-replay-v1",
        "source": source,
        "passed": True,
        "native_tests": 28,
        "new_tests": 7,
        "distinct_native_workflows": len(uids),
        "measurements": metrics,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("summary", type=Path)
    a = p.parse_args()
    a.summary.write_text(
        json.dumps(verify(a.directory), sort_keys=True, indent=2, allow_nan=False)
        + "\n"
    )
