//! Measurements on the accepted trajectory. Fields are stored in starred
//! units. The ROW magnetic diagnostics undo the square root of the scale.
use super::*;
use mhd_vector_pot::{moving3::StepReport3, operators3::independent_divergences};
use moving_mesh::three_d::FaceKey3;

pub(super) fn line(out: &mut impl Write, tag: &str, i: usize, values: &[f64]) -> Result<()> {
    write!(out, "{tag} {i}")?;
    for v in values {
        if !v.is_finite() {
            return Err("nonfinite guide diagnostic".into());
        }
        write!(out, " {v:.17e}")?;
    }
    writeln!(out)?;
    Ok(())
}

pub(super) fn transport(
    gas: &PeriodicMhd3,
    mass: &[f64],
    report: &StepReport3,
    old: &Field,
    new: &Field,
    a: f64,
    b: f64,
) -> Result<[f64; 3]> {
    let mut delta = vec![0.; mass.len()];
    let mut total = 0.;
    let mut work = 0.;
    let index = |id: CellId| -> Result<usize> {
        let i = usize::try_from(id.entity().counter())?;
        if i >= mass.len() || gas.geometry().cells()[i].generator.id != id {
            return Err("unknown face owner".into());
        }
        Ok(i)
    };
    let potential = |i: usize| 0.5 * (a * old.potential[i] + b * new.potential[i]);
    for (key, row) in &report.corrector.exchanges {
        let FaceKey3::Interior { lo, hi, .. } = key else {
            return Err("nonperiodic face".into());
        };
        let (l, r) = (index(*lo)?, index(*hi)?);
        if l != r {
            delta[l] -= row[0];
            delta[r] += row[0];
            total += row[0].abs();
            work += row[0] * (potential(l) - potential(r));
        }
    }
    let error = gas
        .cells()
        .iter()
        .zip(mass)
        .zip(delta)
        .map(|((v, m), dm)| (v.conserved[0] - m - dm).abs())
        .sum();
    Ok([total, error, work])
}

fn norm(v: Vec3) -> f64 {
    dot(v, v).sqrt()
}

// Positive sine convention. The two density modes are normalized by their
// measured species masses. Gas q_x, Bc_y and P* are volume projections on
// the unit box, with the homogeneous reference subtracted before summation.
pub(super) fn modes(state: &State, points: &[Point], r: usize) -> [f64; 10] {
    let k = TAU * r as f64;
    let root_a = state.case.epoch(state.j).sqrt();
    let gas = &state.gas;
    let (baryons, dark) = points.split_at(state.case.cells());
    let mut values = [0.; 10];
    for (species, body) in [baryons, dark].into_iter().enumerate() {
        let mut mass = 0.;
        for (i, p) in body.iter().enumerate() {
            let (s, c) = (k * p.position()[0]).sin_cos();
            mass += p.mass();
            values[2 * species] += 2. * p.mass() * c;
            values[2 * species + 1] += 2. * p.mass() * s;
            if species == 0 {
                let u = gas.primitives()[i];
                let volume = gas.geometry().cells()[i].volume;
                let fields = [
                    u.velocity[0],
                    u.magnetic[1] / root_a - state.case.guide(),
                    u.pressure - PRESSURE,
                ];
                for (slot, field) in [4, 6, 8].into_iter().zip(fields) {
                    values[slot] += 2. * volume * field * c;
                    values[slot + 1] += 2. * volume * field * s;
                }
            }
        }
        values[2 * species] /= mass;
        values[2 * species + 1] /= mass;
    }
    values
}

pub(super) fn boundary(out: &mut impl Write, state: &State, field: &Field) -> Result<()> {
    let gas = &state.gas;
    let points = state.catalogue()?;
    let cells = state.case.cells();
    let a = state.case.epoch(state.j);
    let mut momentum = [0.; 3];
    let mut force = [0.; 3];
    let mut half_sum = 0.;
    let mut speed = 0_f64;
    let mut acc = 0_f64;
    for ((p, &g), &phi) in points.iter().zip(&field.acceleration).zip(&field.potential) {
        let q = p.canonical_momentum();
        momentum = plus(momentum, q.map(|v| p.mass() * v));
        force = plus(force, g.map(|v| p.mass() * v));
        speed = speed.max(norm(q));
        acc = acc.max(norm(g));
        half_sum += 0.5 * p.mass() * phi;
    }
    let mut rho_min = f64::INFINITY;
    let mut rho_max = 0_f64;
    let mut p_min = f64::INFINITY;
    let mut p_max = 0_f64;
    let mut mean = [0.; 3];
    let mut b_error = 0_f64;
    for (u, c) in gas.primitives().iter().zip(gas.geometry().cells()) {
        if !(u.density > 0. && u.pressure > 0.) {
            return Err("invalid gas closure".into());
        }
        rho_min = rho_min.min(u.density);
        rho_max = rho_max.max(u.density);
        p_min = p_min.min(u.pressure);
        p_max = p_max.max(u.pressure);
        let bc = u.magnetic.map(|x| x / a.sqrt());
        mean = plus(mean, bc.map(|x| c.volume * x));
        b_error = b_error.max(norm(plus(bc, [0., -state.case.guide(), 0.])));
    }
    let div = &independent_divergences(gas.geometry(), &[gas.field()])?[0];
    let mut peaks = [0.; 3];
    for (peak, rows) in peaks
        .iter_mut()
        .zip([&div.cell_ls, &div.face_mean, &div.face_limited])
    {
        if rows.len() != cells || rows.iter().any(|v| !v.is_finite()) {
            return Err("invalid divergence sample".into());
        }
        *peak =
            rows.iter().map(|x| x.abs()).fold(0., f64::max) / (state.case.side() as f64 * a.sqrt());
    }
    let mass = points[..cells].iter().map(Point::mass).sum();
    let dark = state.dm.iter().map(Point::mass).sum();
    let gas_energy = gas.cells().iter().map(|c| c.conserved[4]).sum();
    let kinetic = state
        .dm
        .iter()
        .map(|p| {
            let q = p.canonical_momentum();
            0.5 * p.mass() * dot(q, q)
        })
        .sum();
    let [px, py, pz] = momentum;
    let [fx, fy, fz] = force;
    let [bx, by, bz] = mean;
    let [ls, face, limited] = peaks;
    line(
        out,
        "ROW",
        state.j,
        &[
            a,
            gas.time(),
            mass,
            dark,
            px,
            py,
            pz,
            fx,
            fy,
            fz,
            speed,
            acc,
            rho_min,
            rho_max,
            p_min,
            p_max,
            gas_energy,
            kinetic,
            field.mesh_pair,
            field.mesh_self,
            field.tree,
            half_sum - field.mesh_pair - field.tree,
            bx,
            by,
            bz,
            b_error,
            ls,
            face,
            limited,
            state.magnetic,
            state.gravity,
        ],
    )?;
    if state.case.warm() {
        let tag = format!("MODE {}", state.j);
        for r in 1..=3 {
            line(out, &tag, r, &modes(state, &points, r))?;
        }
    }
    if state.grid != Grid::Original {
        grid::planes(out, state)?;
    }
    if let Some(record) = &field.volume {
        record.write(out, state.j)?;
    }
    if state.j == 0 || state.j == state.case.steps() {
        writeln!(out, "CELLS {cells}")?;
        for (i, p) in points.iter().enumerate() {
            let [x, y, z] = p.position();
            let [gx, gy, gz] = field.acceleration[i];
            let potential = field.potential[i];
            if i < cells {
                let row = gas.cells()[i];
                let volume = gas.geometry().cells()[i].volume;
                let [m, jx, jy, jz, e] = row.conserved;
                let [ax, ay, az] = row.potential;
                let [bx, by, bz] = gas.field()[i];
                line(
                    out,
                    "GAS",
                    i,
                    &[
                        x, y, z, volume, m, jx, jy, jz, e, ax, ay, az, row.phi, bx, by, bz, gx, gy,
                        gz, potential,
                    ],
                )?;
            } else {
                let [qx, qy, qz] = p.canonical_momentum();
                line(
                    out,
                    "DM",
                    i - cells,
                    &[x, y, z, p.mass(), qx, qy, qz, gx, gy, gz, potential],
                )?;
            }
        }
    }
    Ok(())
}
