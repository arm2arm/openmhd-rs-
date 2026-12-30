//! Per-window capacity maxima under #553. Never sum maxima to infer RSS.
use super::*;
use parallel::profile::{active, capacity, metric, stage};

pub(super) fn payload<K, V>(name: &'static str, map: &BTreeMap<K, V>) {
    metric(name, map.len() * size_of::<(K, V)>());
}

pub(super) fn accepted(a: &Accepted) {
    if !active() {
        return;
    }
    let _inventory = stage("inventory");
    let g = a.epoch.support.geometry();
    let cells = g.cells();
    let near = g.near();
    let visible = near.map_or(cells.len(), |m| m.cells().iter().filter(|&&b| b).count());
    metric("mesh_owned", a.state.len());
    metric("mesh_remote_with_faces", visible - a.state.len());
    metric("mesh_resident", cells.len());
    metric("full.cells", size_of_val(cells));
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
    metric("owned.state", capacity(&a.state));
    metric("owned.field", capacity(&a.closure.b));
    metric("owned.primitives", capacity(&a.closure.gas));
    metric("owned.raw", capacity(&a.rates.raw));
    metric("owned.chi", capacity(&a.rates.chi));
    metric("owned.defect", capacity(&a.rates.defect));
    metric("owned.averages", capacity(&a.rates.averages));
    payload("owned.face_rates_payload", &a.rates.face_flux);
    metric(
        "owned.history",
        a.earlier
            .iter()
            .flat_map(|h| &h.0)
            .flat_map(|parts| parts.iter())
            .map(capacity)
            .sum(),
    );
}

pub(super) fn report(step: &OwnedStep3) {
    metric("trial.predictor", capacity(&step.predictor.cells));
    metric("trial.predictor_field", capacity(&step.predictor.field));
    payload("trial.ledger_payload", step.ledger.faces());
    for stage in [&step.report.predictor, &step.report.corrector] {
        metric("trial.target", capacity(&stage.target_field));
        metric("trial.transfers", capacity(&stage.magnetic_transfers));
        payload("trial.exchange_payload", &stage.exchanges);
    }
}
