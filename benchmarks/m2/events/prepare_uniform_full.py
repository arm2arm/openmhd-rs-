"""Stage the registered full C01 topology case from its reviewed initialization."""

import argparse
import gzip
import json
import tempfile
from pathlib import Path

from uniform_flow import encoded, file_record, native_arguments, require, review, sha

STAGED = ("program.gz", "run.py", "case.json", "reana.yaml")
LEVEL = 8


def prepare(initial, original_stage, destination):
    if destination.exists():
        raise FileExistsError(destination)
    selection_bytes = (initial / "selection.json").read_bytes()
    selection = json.loads(selection_bytes)
    require(selection["schema"] == "m2c-uniform-topology-input-v1"
            and selection["case"] == "p-28-1-012"
            and selection["arguments"] == native_arguments(selection["literal"]),
            "registered central topology selection and arguments")
    witness_bytes = (initial / "initial-review.json").read_bytes()
    witness = json.loads(witness_bytes)
    require(witness["passed"] is True and review(selection, initial) == witness,
            "independently reviewed original initialization")

    retained = {name: (original_stage / name).read_bytes() for name in STAGED}
    inputs = json.loads((initial / "native-inputs.json").read_bytes())
    require(inputs["uuid"] == witness["native"]
            and inputs["files"] == {name: file_record(data) for name, data in retained.items()}
            and retained["case.json"] == (initial / "native-case.json").read_bytes(),
            "exact original uploaded files")
    original_case = json.loads(retained["case.json"])
    require(original_case["binary"] == witness["binary"] == sha(gzip.decompress(retained["program.gz"]))
            and original_case["runner"] == sha(retained["run.py"])
            and original_case["source"] == witness["source"] and original_case["build"] == witness["build"]
            and original_case["seconds"] == 1800 and original_case["program"] == "m2c-event-initial",
            "matching initialized executable and 30-minute native limit")
    schema = json.loads(retained["reana.yaml"])
    step, = schema["workflow"]["specification"]["steps"]
    require(set(schema["inputs"]["files"]) == set(STAGED) - {"reana.yaml"}
            and set(schema["outputs"]["files"]) == {"result.json", "stderr.txt"}
            and step["kubernetes_cpu_request"] == step["kubernetes_cpu_limit"] == "2"
            and step["kubernetes_memory_limit"] == "8Gi"
            and step["commands"][0].endswith("timeout 1980 python3 -B run.py"),
            "registered C01 workflow resources and entry point")

    configured = dict(
        original_case,
        key="c01full-p28-level8",
        args=["--branch", str(LEVEL), "full", "contact-refined", *selection["arguments"]],
    )
    files = dict(retained, **{"case.json": encoded(configured)})
    plan = dict(
        schema="m2c-c01-full-topology-preparation-v1",
        mode="preparation",
        level=LEVEL,
        native_initialization=witness["native"],
        initial_review=sha(witness_bytes),
        selection=sha(selection_bytes),
        source=configured["source"],
        build=configured["build"],
        binary=configured["binary"],
        workflow="openmhd-c01-full-p28-" + sha(files["case.json"])[:16] + ".1",
        specification=sha(files["reana.yaml"]),
        inputs={name: sha(files[name]) for name in STAGED if name != "reana.yaml"},
        resources=dict(cpu_threads=2, memory="8Gi", native_timeout_seconds=1800),
        prerequisites=["F01", "F02", "full stage and coupling review"],
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".c01-prepare-", dir=destination.parent) as work:
        stage = Path(work) / "case"
        stage.mkdir()
        for name, body in files.items():
            (stage / name).write_bytes(body)
        (stage / "plan.json").write_bytes(encoded(plan))
        if destination.exists():
            raise FileExistsError(destination)
        stage.rename(destination)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial", type=Path, help="reviewed uniform-69 initialization directory")
    parser.add_argument("original_stage", type=Path, help="files uploaded to the original initialization workflow")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    plan = prepare(args.initial, args.original_stage, args.destination)
    print(plan["workflow"])


if __name__ == "__main__":
    main()
