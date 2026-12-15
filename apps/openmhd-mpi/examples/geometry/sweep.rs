//! Exercise the two owner-local ledgers before reading the replicated controls.
//! The complete initial mesh supplies a common endpoint fixture for the test only.
use galaxy_types::CellId;
use mhd_io::{Encoder, digest};
use mhd_parallel::layout::Layout;
use moving_mesh::three_d::{
    HalfSpaceOracle3, LocalSupportedGeometry3, ValidatedGeometry3, generator_endpoints3,
    prescribed_motion_rates3,
    sweeps::{LocalSweeps3, SharedSweeps3},
};
use openmhd_mpi::transport::MpiLayout;
use std::collections::BTreeMap;

fn fingerprint(data: &mut [u8; 32], kind: &[u8], ordinal: usize, w: &[f64]) {
    let mut e = Encoder::new();
    e.usize(ordinal);
    for &x in w {
        e.float(x);
    }
    for (a, b) in data.iter_mut().zip(digest(&[kind, &e.finish()])) {
        *a ^= b;
    }
}

fn states(id: CellId, predicted: bool) -> [f64; 3] {
    let q = (id.entity().counter() % 127) as f64 / 128.;
    [1., if predicted { 1. - q } else { q }, -2.]
}

fn check_stage(
    stage: &str,
    layout: &MpiLayout<'_>,
    actual: &LocalSweeps3<'_, MpiLayout<'_>>,
    control: &SharedSweeps3,
    start: &ValidatedGeometry3,
    end: &ValidatedGeometry3,
    owners: &[usize],
) -> Result<(), String> {
    let rank = layout.rank();
    let predictor = stage == "euler";
    let n = owners.len();
    let component = &control.components[0];
    let cond = actual.component.grounded_condition_inf;
    let condition_error = (cond / component.grounded_condition_inf - 1.).abs();
    if control.components.len() != 1
        || component.count != actual.component.count
        || component.anchor != actual.component.anchor
        || !condition_error.is_finite()
        || condition_error > 1e-10
        || actual.max_raw_relative_defect.to_bits() != control.max_raw_relative_defect.to_bits()
    {
        return Err("graph or raw volume discrepancy".into());
    }
    let complete = |pred| {
        start
            .cells()
            .iter()
            .map(|c| (c.generator.id, states(c.generator.id, pred)))
            .collect::<BTreeMap<_, _>>()
    };
    let owned = |pred| {
        start
            .cells()
            .iter()
            .zip(owners)
            .filter(|(_, r)| **r == rank)
            .map(|(c, _)| (c.generator.id, states(c.generator.id, pred)))
            .collect::<BTreeMap<_, _>>()
    };
    let mut physical = BTreeMap::new();
    let mut reference = BTreeMap::new();
    let mut slots = BTreeMap::new();
    let mut expected_faces = 0;
    let mut first = 0;
    let mut last = 0;
    for (i, (key, row)) in control.faces().iter().enumerate() {
        let [a, b] = control.endpoint_faces()[i];
        let f = a
            .map(|j| &start.faces()[j])
            .unwrap_or_else(|| &end.faces()[b.unwrap()]);
        let left = owners[f.left as usize];
        let right = owners[f.right.unwrap() as usize];
        let flux = [
            -row.raw,
            ((i % 31) as f64 - 15.) / (1024. * n as f64),
            2. * row.raw,
        ];
        reference.insert(*key, flux);
        if left == rank {
            physical.insert(*key, flux);
        }
        if left == rank || right == rank {
            let at = [a.map(|_| first), b.map(|_| last)];
            first += usize::from(a.is_some());
            last += usize::from(b.is_some());
            slots.insert(*key, (i, at));
            expected_faces += 1;
        }
    }
    if expected_faces != actual.faces().len()
        || !actual.produced().map(|(k, _)| k).eq(physical.keys())
    {
        return Err("incident face coverage or writer".into());
    }
    let old = owned(false);
    let star = (!predictor).then(|| owned(true));
    let mut missing = physical.clone();
    if rank == owners[0] {
        missing.pop_first().ok_or("no anchor face")?;
    }
    if actual.exchanges(&missing, &old, star.as_ref()).is_ok() {
        return Err("accepted missing producer".into());
    }
    let mut bad = old.clone();
    if rank == owners[0] {
        bad.first_entry().unwrap().get_mut()[0] = f64::NAN;
    }
    if actual.exchanges(&physical, &bad, star.as_ref()).is_ok() {
        return Err("accepted invalid state".into());
    }
    let result = actual
        .exchanges(&physical, &old, star.as_ref())
        .map_err(|e| e.to_string())?;
    let expected = control
        .exchanges(
            &reference,
            &complete(false),
            (!predictor).then(|| complete(true)).as_ref(),
        )
        .map_err(|e| e.to_string())?;
    let mut born = 0;
    let mut lost = 0;
    let mut mismatches = 0;
    let mut hash = [0; 32];
    let mut correction = 0_f64;
    let mut exchange = 0_f64;
    let mut increment = 0_f64;
    let mut uniform = 0_f64;
    for (key, row) in actual.faces() {
        let (i, at) = slots[key];
        let base = control.faces()[key];
        if row.weight.to_bits() != base.weight.to_bits()
            || row.raw.to_bits() != base.raw.to_bits()
            || actual.endpoint_faces(key) != Some(at)
        {
            return Err(format!("endpoint or quadrature at {i}"));
        }
        let value = result.faces[key];
        correction = correction.max((row.correction - base.correction).abs());
        for (x, y) in value.iter().zip(expected.faces[key]) {
            exchange = exchange.max((x - y).abs());
        }
        if physical.contains_key(key) {
            born += usize::from(at[0].is_none());
            lost += usize::from(at[1].is_none());
            mismatches += usize::from(row.correction.to_bits() != base.correction.to_bits());
            fingerprint(
                &mut hash,
                b"face",
                i,
                &[
                    row.raw,
                    row.weight,
                    row.correction,
                    value[0],
                    value[1],
                    value[2],
                ],
            );
        }
    }
    for (i, (a, b)) in start.cells().iter().zip(end.cells()).enumerate() {
        if owners[i] != rank {
            continue;
        }
        let id = a.generator.id;
        let dq = result.cell_increments[&id];
        for (x, y) in dq.iter().zip(expected.cell_increments[&id]) {
            increment = increment.max((x - y).abs());
        }
        let scale = a.volume.max(b.volume);
        for (u, d) in [(1., dq[0]), (-2., dq[2])] {
            uniform = uniform.max(((u * a.volume + d) - u * b.volume).abs() / (u.abs() * scale));
        }
        fingerprint(&mut hash, b"cell", i, &dq);
    }
    correction *= n as f64;
    exchange *= n as f64;
    increment *= n as f64;
    let raw = actual.max_raw_relative_defect;
    let gcl = actual.max_corrected_relative_defect;
    let relative = actual.max_relative_face_correction;
    if result.cell_increments.len() != old.len()
        || (n <= 128 && mismatches != 0)
        || [correction, exchange, increment, gcl]
            .iter()
            .any(|&v| !v.is_finite() || v > 1e-12)
        || !uniform.is_finite()
        || uniform > 1.01e-12
    {
        return Err(format!(
            "sweep disagreement {stage} {mismatches} {correction:e} {exchange:e} {increment:e} {gcl:e} {uniform:e}"
        ));
    }
    let signature = hash.map(|x| format!("{x:02x}")).join("");
    println!(
        "SWEEP {stage} {rank} {} {first} {last} {expected_faces} {} {born} {lost} {mismatches} {raw:e} {relative:e} {gcl:e} {cond:e} {condition_error:e} {correction:e} {exchange:e} {increment:e} {uniform:e} {signature}",
        old.len(),
        physical.len()
    );
    Ok(())
}

pub(super) fn check(
    patch: &LocalSupportedGeometry3,
    full: &ValidatedGeometry3,
    owners: &[usize],
    layout: &MpiLayout<'_>,
    n: usize,
    local_sites: bool,
    narrow: bool,
) -> Result<(), String> {
    let dt = 1. / n as f64;
    let all = full
        .cells()
        .iter()
        .enumerate()
        .map(|(i, c)| {
            let id = c.generator.id;
            let mut v = if patch.is_cartesian_product() {
                let [x, y, z] = [i % n, (i / n) % n, i / (n * n)];
                let indices = if n == 4 { [y, z, x] } else { [x, y, z] };
                indices.map(|k| if k < n / 2 { 0.0625 } else { -0.0625 })
            } else {
                super::motion::field(id, 0)
            };
            v[0] += 1.;
            v[1] -= 0.5;
            (id, v)
        })
        .collect::<BTreeMap<_, _>>();
    let sites = generator_endpoints3(full, &all, dt).map_err(|e| e.to_string())?;
    let team = Some(&layout.team);
    let (end, _) = if local_sites {
        super::distributed(patch.domain(), &sites, owners, layout, "end", narrow)?
    } else {
        HalfSpaceOracle3::build_local_supported_periodic(
            patch.domain(),
            &sites,
            owners,
            layout,
            team,
        )?
    };
    let v = patch
        .owned_cells()
        .map(|(_, c)| (c.generator.id, all[&c.generator.id]))
        .collect::<BTreeMap<_, _>>();
    let initial = patch.motion_plan(owners, layout)?.apply(&v, team)?;
    let plan = end.motion_plan(owners, layout)?;
    let rates = plan.apply(&v, team)?;
    let mut wrong = v.clone();
    if layout.rank() == owners[0] {
        wrong.first_entry().unwrap().get_mut()[0] += 1.;
    }
    let bad = plan.apply(&wrong, team)?;
    if LocalSweeps3::heun(&initial, &bad, dt, owners, layout).is_ok() {
        return Err("accepted changed trajectory".into());
    }
    let invalid = if layout.rank() == owners[0] { -dt } else { dt };
    if LocalSweeps3::euler(&initial, &end, invalid, owners, layout).is_ok() {
        return Err("accepted bad timestep".into());
    }
    let euler =
        LocalSweeps3::euler(&initial, &end, dt, owners, layout).map_err(|e| e.to_string())?;
    let heun =
        LocalSweeps3::heun(&initial, &rates, dt, owners, layout).map_err(|e| e.to_string())?;
    let (control, _) = HalfSpaceOracle3::build_supported_owned_periodic(
        patch.domain(),
        &sites,
        owners,
        layout,
        team,
    )?;
    if local_sites {
        super::compare(&end, &control, owners, layout.rank())?;
    }
    let last = control.geometry();
    let old = prescribed_motion_rates3(full, &all, [0.; 3]).map_err(|e| e.to_string())?;
    let new = prescribed_motion_rates3(last, &all, [0.; 3]).map_err(|e| e.to_string())?;
    let a = SharedSweeps3::euler(full, &old, last, dt).map_err(|e| e.to_string())?;
    let b = SharedSweeps3::heun(full, &old, last, &new, dt).map_err(|e| e.to_string())?;
    check_stage("euler", layout, &euler, &a, full, last, owners)?;
    check_stage("heun", layout, &heun, &b, full, last, owners)?;
    Ok(())
}
