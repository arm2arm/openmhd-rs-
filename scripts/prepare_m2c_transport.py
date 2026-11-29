"""Prepare independent REANA one-box magnetic transport cases from the measured releases."""

import argparse
import gzip
import io
import itertools
import json
import os
import tarfile
import tempfile
from pathlib import Path

from prepare_general_geometry_jobs import ROOT, digest, stage, write_json

NATIVE = "m2c_one_box_transport/c3ff2b0b26/one-box-build.tar.gz"
NATIVE_SHA = "2e6be2560214d4a8a37667b89a45aef939efb67c2658f03e39ef5c222a5da912"
DRIVERS = "m2c_compact_fields/3b5f79f30a/transport-controls.tar.gz"
DRIVERS_SHA = "bc273372e0eabc15dff3fe20998dbd172199ed67b240dee1fb4f0731886822e4"
MATRICES = {
    "F01": ("campaign.json", "b4a1675ddd237e1982608bd4745dad2f879c41aa0c89415ab7915d314f0250b1"),
    "F02": (
        "compact-campaign.json",
        "7c2439cfc0de62adbf194fef1aa6e3f4caaeb82b40e836b356bf61b4f8cc6563",
    ),
}
FOURIER_MODULES = (
    "m2b_o02",
    "m2b_periodic_geometry",
    "m2c_shared_face_map",
    "m2c_shared_face_spatial",
    "m2c_one_box",
)
COMPACT_MODULES = (
    "compact_diagnostics",
    "compact_field",
    "fourier_cell",
    "one_box",
    "m2c_compact_mesh",
    "m2c_compact_quadrature",
    "m2c_compact_transport",
)
PROGRAM = "m2c-one-box.gz"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def original_archive(path, expected):
    body = path.read_bytes()
    require(
        digest(body) == expected, "Archive digest differs from the measured release: " + path.name
    )
    with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
        return {m.name: archive.extractfile(m).read() for m in archive}


def materials(benchmark, root):
    reference = root / "tests/reference"
    native = original_archive(reference / NATIVE, NATIVE_SHA)
    terminal, service, build = (
        json.loads(native[n]) for n in ("terminal.json", "service.json", "build.json")
    )
    package = build["programs"]["m2c-one-box"]
    program = gzip.decompress(native[PROGRAM])
    require(
        terminal["status"] == "finished"
        and terminal["version"] == 1
        and terminal["id"] == service["uuid"]
        and service["outputs"]["outputs/smooth/" + PROGRAM]
        == {"sha256": digest(native[PROGRAM]), "bytes": len(native[PROGRAM])}
        and digest(native[PROGRAM]) == package["compressed_sha256"]
        and digest(program) == package["sha256"]
        and len(program) == package["bytes"]
        and program.startswith(b"\x7fELF\x02\x01")
        and int.from_bytes(program[18:20], "little") == 62,
        "Original Linux x86-64 field transport executable",
    )
    evidence = original_archive(reference / DRIVERS, DRIVERS_SHA)
    summary, plan, preflight = (
        json.loads(evidence[n]) for n in ("summary.json", "plan.json", "import/output/result.json")
    )
    require(
        summary["passed"] is preflight["passed"] is True
        and preflight["methods"] == 0
        and summary["source"] == plan["source"] == preflight["job"]["source"]
        and set(summary["methods"]) == {".".join(s) for s in preflight["resolved"]}
        and len(summary["methods"]) == 18
        and all(m["passed"] is True for m in summary["methods"].values()),
        "Original transport driver import and method results",
    )
    name, expected = MATRICES[benchmark]
    matrix = (root / "benchmarks/m2/advection" / name).read_bytes()
    require(digest(matrix) == expected, "Registered campaign changed: " + name)
    cases = json.loads(matrix)
    names = FOURIER_MODULES + (COMPACT_MODULES if benchmark == "F02" else ())
    common = {m + ".py": evidence["source/" + m + ".py"] for m in names}
    require(
        all(digest(b) == plan["sources"][name] for name, b in common.items()),
        "Source differs from the actual driver preflight",
    )
    common.update({PROGRAM: native[PROGRAM], "campaign.json": matrix})
    lineage = {
        "source": build["source"],
        "parent": terminal["id"],
        "binary_sha256": package["sha256"],
        "protocol": summary["source"],
        "python_import": summary["parent"]["uuid"],
        "native_archive_sha256": NATIVE_SHA,
        "control_archive_sha256": DRIVERS_SHA,
    }
    return cases, common, lineage


def configurations(matrix):
    benchmark = matrix["benchmark"]
    variants = matrix["means"] if benchmark == "F01" else matrix["fields"]
    for motion, mesh, variant, n in itertools.product(
        matrix["motions"], matrix["meshes"], variants, matrix["resolutions"]
    ):
        name = f"{benchmark.lower()}-{motion}-{mesh}-{variant.replace('_', '-')}-n{n}"
        yield (
            name,
            {
                "benchmark": benchmark,
                "motion": motion,
                "mesh": mesh,
                "n": n,
                "field": variant if benchmark == "F02" else "fourier",
                "mean": matrix["mean"] if benchmark == "F02" else variant,
            },
        )


def prepare(benchmark, destination, case=None, *, root=ROOT):
    if destination.exists():
        raise FileExistsError(destination)
    matrix, common, lineage = materials(benchmark, root)
    selected = [(key, v) for key, v in configurations(matrix) if case is None or key == case]
    require(selected, "Unknown transport case: " + str(case))
    resources = matrix["resources"]
    common_pins = {n: digest(b) for n, b in common.items()}
    command = matrix["command"].removeprefix("python3 -B ")
    plan = {
        "benchmark": benchmark,
        "lineage": lineage,
        "resources": resources,
        "final_time": matrix["final_time"],
        "prerequisites": (
            ["M02", "O02", "O03", "moving-target design review"]
            if benchmark == "F01"
            else ["F01", "accepted incremental/GCL design"]
        ),
        "mode": "preparation",
        "cases": [],
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".m2c-transport-", dir=destination.parent) as temp:
        batch = Path(temp) / "batch"
        batch.mkdir()
        template = None
        for key, config in selected:
            directory = batch / key
            selection = encoded(
                dict(
                    config,
                    **lineage,
                    threads=resources["cpu_threads"],
                    binary_parts=[PROGRAM],
                    inputs=common_pins,
                )
            )
            local_inputs = {**common_pins, "selection.json": digest(selection)}
            payload = encoded({"input_sha256": local_inputs})
            if template is None:
                built = stage(
                    directory,
                    {**common, "selection.json": selection, "payload.json": payload},
                    command,
                    matrix["outputs"],
                    resources["cpu_threads"],
                    resources["memory"],
                    resources["timeout_seconds"],
                    "advect-" + benchmark.lower(),
                    output_prefix="",
                )
                spec_hash = built["workflow_sha256"]
                template = directory
            else:
                directory.mkdir()
                # All cases have the same immutable sources, binary, resources and command.
                for name in (*common, "reana.yaml"):
                    os.link(template / name, directory / name)
                (directory / "selection.json").write_bytes(selection)
                (directory / "payload.json").write_bytes(payload)
            payload_sha = digest(payload)
            plan["cases"].append(
                {
                    "directory": key,
                    "workflow": f"openmhd-{key}-{payload_sha[:12]}.1",
                    "inputs": {**local_inputs, "payload.json": payload_sha},
                    "payload_sha256": payload_sha,
                    "workflow_sha256": spec_hash,
                }
            )
        write_json(batch / "plan.json", plan)
        if destination.exists():
            raise FileExistsError(destination)
        batch.rename(destination)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", choices=sorted(MATRICES))
    parser.add_argument("destination", type=Path)
    parser.add_argument("--case", help="Stage just the named resolution, field, mesh and motion")
    args = parser.parse_args()
    result = prepare(args.benchmark, args.destination, args.case)
    print(
        f"Prepared {len(result['cases'])} independent {args.benchmark} cases in {args.destination}"
    )


if __name__ == "__main__":
    main()
