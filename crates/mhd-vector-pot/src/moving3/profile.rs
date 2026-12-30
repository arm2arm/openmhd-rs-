//! Inventory of a single accepted wave epoch. No allocation of a second
//! catalogue. Shared backing arrays are counted once within each named group.
use super::PeriodicMhd3;
use moving_mesh::parallel::{
    peers,
    profile::{capacity, metric, stage},
};

pub(super) fn accepted(sim: &PeriodicMhd3) {
    let _inventory = stage("inventory");
    let g = sim.geometry();
    let p = peers::current().expect("profiled wave peers");
    let cells = g.cells();
    let owned = peers::range(p.rank(), p.size(), cells.len());
    let near = g.near();
    let visible = near.map_or(cells.len(), |m| m.cells().iter().filter(|&&b| b).count());
    metric("mesh_owned", owned.len());
    metric("mesh_remote_with_faces", visible - owned.len());
    metric("mesh_resident", cells.len());
    metric("full.cells", size_of_val(cells));
    metric(
        "full.cell_moments",
        cells
            .iter()
            .filter(|c| c.central_second_moment().is_ok())
            .count()
            * size_of::<[[f64; 3]; 3]>(),
    );
    metric(
        "mesh.incidences",
        cells.iter().map(|c| capacity(&c.incidences)).sum(),
    );
    let [
        faces,
        slots,
        width,
        tensors,
        fans,
        tensor,
        fan,
        polygons,
        arrays,
    ] = g.surface_storage();
    metric("faces", faces);
    metric("faces_global", near.map_or(faces, |m| m.all_faces()));
    metric(
        if near.is_none() {
            "full.faces"
        } else {
            "mesh.near_faces"
        },
        slots * width,
    );
    metric("mesh.tensors", tensors * tensor);
    metric("mesh.fans", fans * fan);
    metric("mesh.polygons", polygons);
    metric("mesh.charts", arrays);
    metric("full.state", capacity(&sim.state));
    metric("full.field", capacity(&sim.closure.b));
    metric("full.primitives", capacity(&sim.closure.gas));
    metric(
        "full.velocity_payload",
        sim.velocity.len() * size_of::<(super::CellId, super::Vec3)>(),
    );
    let rates = &sim.staged;
    metric("full.raw", capacity(&rates.raw));
    metric("full.chi", capacity(&rates.chi));
    metric("full.defect", capacity(&rates.defect));
    metric("full.limits", capacity(&rates.cell_timestep_limits));
    metric("full.averages", capacity(&rates.average_rows));
    metric(
        if near.is_none() {
            "full.face_rates"
        } else {
            "mesh.face_rates"
        },
        capacity(&rates.face_rows),
    );
    if let Some(history) = &sim.earlier {
        metric(
            "full.history",
            history
                .0
                .iter()
                .flat_map(|parts| parts.iter())
                .map(capacity)
                .sum(),
        );
    }
}
