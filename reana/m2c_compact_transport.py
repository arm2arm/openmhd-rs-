"""Execute one registered F02 compact-field crossing using the native Heun transport solver."""

from pathlib import Path

import numpy as np
from compact_diagnostics import centroid_fields, measure
from compact_field import box_energy, profile
from m2c_compact_mesh import cell_fields
from m2c_one_box import FLOW, advance, check, run_workflow
from m2c_shared_face_map import sha

SCHEMA = "openmhd-f02-evolution-v1"


def execute(selection, advance_case=None):
    kind = selection["field"]
    profile(kind)
    check(
        selection["benchmark"] == "F02" and selection["mean"] == "zero",
        "F02 requires a zero imposed field",
    )
    motion = selection["motion"]
    data = {}

    def initialize(positions):
        a, b, region = centroid_fields(positions, 0, kind)
        data.update(initial_point_reference_b=b, initial_point_region=region)
        return a

    crossing = (advance if advance_case is None else advance_case)(selection, initialize)
    mesh = crossing.mesh
    rows = crossing.rows
    centroid, volumes = rows[:, :3], rows[:, 3]
    shift = FLOW if motion == "comoving" else (0, 0, 0)
    lower, upper, ref = cell_fields(selection["n"], mesh, crossing.cubic, kind, 1, shift)
    target_a, target_b, region = centroid_fields(centroid, 1, kind)
    data.update(
        initial_sites=crossing.points,
        initial_centroids=crossing.initial_centroids,
        initial_volumes=crossing.initial_volumes,
        initial_a=crossing.initial_a,
        initial_discrete_b=rows[:, 7:10],
        centroid=centroid,
        volumes=volumes,
        potential=rows[:, 4:7],
        magnetic=rows[:, 10:13],
        dimensional_divergence=rows[:, 13:16],
        point_reference_a=target_a,
        point_reference_b=target_b,
        point_region=region,
        volume_reference_lower=lower,
        volume_reference_upper=upper,
    )
    for i, key in enumerate(("left", "right", "image")):
        data["initial_face_" + key] = crossing.initial_faces[i]
        data["final_face_" + key] = mesh[key]
    np.savez_compressed("observations.npz", **data)
    stats = measure(data, kind)
    checks = {"cell_reference_width": ref["maximum_component_width"] <= 1e-7}
    if motion == "comoving":
        checks["discrete_a_drift"] = stats["max_discrete_a_change"] <= 1e-10
        checks["discrete_b_drift"] = stats["max_discrete_b_change"] <= 1e-10
    if motion == "deforming":
        checks["deformed_geometry"] = (
            crossing.max_centroid_site_speed_difference > 0
            and not np.array_equal(centroid, crossing.initial_centroids)
        )
    return dict(
        schema=SCHEMA,
        selection=selection,
        complete=True,
        passed=all(checks.values()),
        checks=checks,
        time=float(crossing.clock),
        min_dt=float(crossing.dt_min),
        max_dt=float(crossing.dt_max),
        steps=crossing.diagnostics["native_steps"],
        diagnostics=crossing.diagnostics,
        max_stage_mean_error=float(crossing.max_mean_error),
        uniform_gauge=crossing.gauge.tolist(),
        max_centroid_site_speed_difference=crossing.max_centroid_site_speed_difference,
        continuum_box_magnetic_energy=list(map(str, box_energy(kind))),
        reference=ref,
        measurements=stats,
        initial_input_sha256=crossing.initial_input_sha256,
        native_output_sha256=sha(Path("native.bin")),
    )


if __name__ == "__main__":
    run_workflow(execute, SCHEMA, ("native.bin",))
