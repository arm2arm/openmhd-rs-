//! Evaluate owner-only velocities first, then compare with the full catalogue.
use galaxy_types::CellId;
use mhd_parallel::layout::Layout;
use moving_mesh::three_d::{LocalSupportedGeometry3, ValidatedGeometry3, prescribed_motion_rates3};
use openmhd_mpi::transport::MpiLayout;
use std::collections::BTreeMap;

const BOOST: [f64; 3] = [0.5, -0.25, 0.125];

pub(super) fn field(id: CellId, mode: u8) -> [f64; 3] {
    let i = id.entity().counter();
    std::array::from_fn(|k| {
        let v = (((i + 1) * [17, 23, 29][k]) % 61) as f64 / 256. - 30. / 256.;
        match mode {
            0 => v,
            1 => v + BOOST[k],
            _ => BOOST[k],
        }
    })
}

pub(super) fn check(
    patch: &LocalSupportedGeometry3,
    full: &ValidatedGeometry3,
    owners: &[usize],
    layout: &MpiLayout<'_>,
) -> Result<(), String> {
    let rank = layout.rank();
    let mut stale = owners.to_vec();
    stale.pop();
    if patch.motion_plan(&stale, layout).is_ok() {
        return Err("accepted stale motion cut".into());
    }
    let start = layout.bytes_received.get();
    let plan = patch.motion_plan(owners, layout)?;
    let validation = layout.bytes_received.get() - start;
    let input = |m| {
        patch
            .owned_cells()
            .map(|(_, c)| (c.generator.id, field(c.generator.id, m)))
            .collect::<BTreeMap<_, _>>()
    };
    for fault in 0..2 {
        let mut bad = input(0);
        if owners[0] == rank {
            let key = full.cells()[0].generator.id;
            if fault == 0 {
                bad.remove(&key);
            } else {
                bad.insert(key, [f64::NAN; 3]);
            }
        }
        if plan.apply(&bad, Some(&layout.team)).is_ok() {
            return Err("accepted invalid velocity".into());
        }
    }
    let before = layout.bytes_received.get();
    let base = plan.apply(&input(0), Some(&layout.team))?;
    let shifted = plan.apply(&input(1), Some(&layout.team))?;
    let uniform = plan.apply(&input(2), Some(&layout.team))?;
    let payload = layout.bytes_received.get() - before;
    let mut volume = 0_f64;
    let mut cell_delta = 0_f64;
    let mut face_delta = 0_f64;
    for (mode, actual) in [(0, &base), (1, &shifted), (2, &uniform)] {
        let all = full
            .cells()
            .iter()
            .map(|c| (c.generator.id, field(c.generator.id, mode)))
            .collect();
        let control = prescribed_motion_rates3(full, &all, [0.; 3]).map_err(|e| e.to_string())?;
        let mut sum = 0.;
        for i in 0..full.cells().len() {
            sum += control.cell(full.cell_ref(i).unwrap()).unwrap().volume_rate;
        }
        volume = volume.max(sum.abs());
        if actual.faces().len() != patch.faces().len()
            || actual.cells().len() != patch.owned_cells().len()
        {
            return Err("incomplete rate rows".into());
        }
        for (face, r) in actual.faces() {
            let i = full
                .faces()
                .binary_search_by_key(&face.key, |f| f.key)
                .map_err(|_| "missing face")?;
            let expected = control.face(full.face_ref(i).unwrap()).unwrap();
            if format!("{r:?}") != format!("{expected:?}") {
                return Err(format!("different face rates at {i}"));
            }
        }
        for (i, r) in actual.cells() {
            let expected = control.cell(full.cell_ref(i).unwrap()).unwrap();
            if format!("{r:?}") != format!("{expected:?}") {
                return Err(format!("different cell rates at {i}"));
            }
        }
    }
    for (((f, a), (_, b)), (_, c)) in base.faces().zip(shifted.faces()).zip(uniform.faces()) {
        let drift = BOOST.iter().zip(f.normal).map(|(x, y)| x * y).sum::<f64>();
        face_delta = face_delta
            .max((b.normal_speed - a.normal_speed - drift).abs())
            .max((c.normal_speed - drift).abs());
    }
    for (((_, a), (_, b)), (_, c)) in base.cells().zip(shifted.cells()).zip(uniform.cells()) {
        cell_delta = cell_delta
            .max((a.volume_rate - b.volume_rate).abs())
            .max(c.volume_rate.abs());
        for (k, v) in BOOST.iter().enumerate() {
            cell_delta = cell_delta
                .max((b.centroid_velocity[k] - a.centroid_velocity[k] - v).abs())
                .max((c.centroid_velocity[k] - v).abs());
        }
    }
    if [volume, cell_delta, face_delta]
        .iter()
        .any(|&v| !v.is_finite() || v > 2e-12)
    {
        return Err(format!(
            "rate closure or boost {volume} {cell_delta} {face_delta}"
        ));
    }
    println!(
        "RATES {rank} {} {validation} {payload} {} {} {volume:e} {cell_delta:e} {face_delta:e}",
        plan.imported(),
        base.faces().len(),
        base.cells().len()
    );
    Ok(())
}
