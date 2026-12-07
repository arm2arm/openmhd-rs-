"""Render the verified donor-cell Athena++ spatial comparison."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    verified = json.loads((root / "verification.json").read_bytes())
    report_bytes = (root / "slabs.json").read_bytes()
    template = root.parent / "ct-midplanes-20261205/render_midplanes.py"
    for data, expected in ((report_bytes, verified["slab_report"]),
                           (template.read_bytes(), verified["reused_renderer"])):
        if dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest()) != expected:
            raise ValueError("the captured slab replay and its renderer are required")
    report = json.loads(report_bytes)
    if (report["role"] != "spatial" or report["exact_statistics_replay"] is not True
            or report["physical_C03"] is not False):
        raise ValueError("the two verified CT reference resolutions are required")
    spec = importlib.util.spec_from_file_location("ct_midplane_renderer", template)
    renderer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(renderer)
    renderer.TITLES["blast"] = "Periodic MHD blast · spatial sensitivity"
    figure = renderer.plot({"data": report["slabs"]["16"]}, "blast")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as target:
        figure.savefig(target, format="png", dpi=160, facecolor="white",
                       metadata={"Software": "OpenMHD-RS"})
    renderer.plt.close(figure)


if __name__ == "__main__":
    main()
