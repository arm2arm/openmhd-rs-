//! Conservative, one-step viscosity diagnostic for the unmagnetized x layers.
//! The Heun fluxes are unchanged. Between Heun and the paired gravity impulse
//! each adjacent pair exchanges x momentum and energy, using pre-exchange speeds.
use super::{FaceReconstruction3, PeriodicMhd3, Result, StepReport3, face_audit};
use crate::{FB, MEAN};
use std::fs::File;
use std::io::{BufWriter, Write};
use std::path::Path;

#[path = "common_viscosity.rs"]
pub(super) mod common;

const GAMMA: f64 = 5. / 3.;
type State = [f64; 5];

fn heat(u: State) -> Result<f64> {
    let [m, jx, jy, jz, energy] = u;
    let h = energy - 0.5 * (jx * jx + jy * jy + jz * jz) / m;
    if !(m > 0. && m.is_finite() && h > 0. && h.is_finite()) {
        return Err("invalid mass or thermal energy in viscosity trial".into());
    }
    Ok(h)
}

fn uniform(cell: State, plane: State, count: f64) -> Result<()> {
    heat(cell)?;
    heat(plane)?;
    let [mass, _, _, _, energy] = plane;
    if (cell[0] * count / mass - 1.).abs() > 1e-10
        || (cell[4] * count / energy - 1.).abs() > 1e-10
        || (cell[1] / cell[0] - plane[1] / mass).abs() > 1e-10
        || cell[2].abs().max(cell[3].abs()) > 1e-10 * cell[0]
    {
        return Err("nonuniform transverse cell in viscosity trial".into());
    }
    Ok(())
}

fn read_planes(gas: &PeriodicMhd3, n: usize) -> Result<Vec<State>> {
    let planes = face_audit::plane_states(n, gas.cells(), gas.field())?;
    if gas.geometry().cells().len() != n.pow(3) {
        return Err("incomplete layer geometry".into());
    }
    for (i, c) in gas.geometry().cells().iter().enumerate() {
        let xyz = [i % n, (i / n) % n, i / (n * n)];
        if c.generator.id.entity().counter() != i as u64
            || c.generator.position != xyz.map(|j| (j as f64 + 0.5) / n as f64)
            || c.volume != (n as f64).powi(-3)
            || c.centroid_offset != [0.; 3]
        {
            return Err("expected fixed regular viscosity layers".into());
        }
        uniform(gas.cells()[i].conserved, planes[i % n], (n * n) as f64)?;
    }
    Ok(planes)
}

#[derive(Clone, Copy, Default)]
struct Plane {
    bound: f64,
    heat: f64,
    deficit: f64,
    shear: f64,
    ratio: f64,
    sum_lambda: f64,
}

#[derive(Clone, Copy, Default)]
struct Face {
    capacity: f64,
    lambda: f64,
    // Both positive from i to i+1, including the periodic seam.
    impulse: f64,
    work: f64,
}

struct Exchange {
    planes: Vec<Plane>,
    right: Vec<Face>,
}

impl Exchange {
    fn new(before: &[State], k0: f64) -> Result<Self> {
        let n = before.len();
        if n < 3 || !(k0.is_finite() && k0 > 0.) {
            return Err("invalid viscosity layers or entropy".into());
        }
        let mut planes = vec![Plane::default(); n];
        let mut right = vec![Face::default(); n];
        for (i, u) in before.iter().enumerate() {
            let p = &mut planes[i];
            p.heat = heat(*u)?;
            p.bound = k0 * (u[0] * n as f64).powf(GAMMA) / ((GAMMA - 1.) * n as f64);
            p.deficit = (p.bound - p.heat).max(0.);
        }
        let q = |i: usize| before[i][1] / before[i][0];
        for (i, face) in right.iter_mut().enumerate() {
            let j = (i + 1) % n;
            face.capacity = 0.5 * before[i][0].min(before[j][0]);
            let shear = face.capacity * (q(i) - q(j)).powi(2);
            planes[i].shear += shear;
            planes[j].shear += shear;
        }
        for p in &mut planes {
            if !(p.bound > 0. && p.bound.is_finite() && p.shear.is_finite())
                || p.deficit > p.shear / 8.
            {
                return Err("insufficient local shear for certified viscosity".into());
            }
            if p.deficit > 0. {
                p.ratio = 4. * p.deficit / p.shear;
            }
        }
        // sum(lambda) <= m/2. With D = sum(lambda * |dq|^2), Cauchy
        // gives gain = D/2 - |sum(I)|^2/(2m) >= D/4 >= deficit.
        for (i, face) in right.iter_mut().enumerate() {
            let j = (i + 1) % n;
            face.lambda = face.capacity * planes[i].ratio.max(planes[j].ratio);
            face.impulse = face.lambda * (q(i) - q(j));
            face.work = face.impulse * (0.5 * (q(i) + q(j)));
            if !face.impulse.is_finite() || !face.work.is_finite() {
                return Err("invalid viscosity exchange".into());
            }
            planes[i].sum_lambda += face.lambda;
            planes[j].sum_lambda += face.lambda;
        }
        Ok(Self { planes, right })
    }

    fn increment(&self, i: usize) -> (f64, f64) {
        let n = self.right.len();
        let l = self.right[(i + n - 1) % n];
        let r = self.right[i];
        (l.impulse - r.impulse, l.work - r.work)
    }

    fn check(&self, before: &[State], after: &[State]) -> Result<()> {
        if before.len() != self.planes.len() || after.len() != before.len() {
            return Err("incomplete viscosity state".into());
        }
        for (i, p) in self.planes.iter().enumerate() {
            let (j, e) = self.increment(i);
            let a = before[i];
            let b = after[i];
            let gain = heat(b)? - p.heat;
            if p.sum_lambda > 0.5 * a[0]
                || a[0] != b[0]
                || a[2..4] != b[2..4]
                || (b[1] - a[1] - j).abs() > 1e-12 * a[0]
                || (b[4] - a[4] - e).abs() > 1e-12 * a[4]
                || gain < p.deficit - 1e-10 * p.bound
            {
                return Err("viscosity exchange or heat certificate failed".into());
            }
        }
        Ok(())
    }

    fn write(&self, mut out: impl Write, before: &[State], after: &[State]) -> Result<()> {
        for (tag, states) in [("BEFORE", before), ("AFTER", after)] {
            for (i, u) in states.iter().enumerate() {
                write!(out, "{tag} {i}")?;
                for v in u {
                    write!(out, " {v:.17e}")?;
                }
                writeln!(out)?;
            }
        }
        let (mut ratio, mut fraction) = (0_f64, 0_f64);
        for (i, p) in self.planes.iter().enumerate() {
            ratio = ratio.max(2. * p.ratio);
            fraction = fraction.max(p.sum_lambda / before[i][0]);
            let gain = heat(after[i])? - p.heat;
            writeln!(
                out,
                "PLANE {i} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {gain:.17e}",
                p.bound, p.heat, p.deficit, p.shear, p.ratio, p.sum_lambda
            )?;
        }
        for (i, f) in self.right.iter().enumerate() {
            writeln!(
                out,
                "RIGHT {i} {:.17e} {:.17e} {:.17e} {:.17e}",
                f.capacity, f.lambda, f.impulse, f.work
            )?;
        }
        writeln!(out, "END {} {ratio:.17e} {fraction:.17e}", before.len())?;
        out.flush()?;
        Ok(())
    }
}

pub(super) fn advance(
    path: &Path,
    n: usize,
    method: FaceReconstruction3,
    gas: &mut PeriodicMhd3,
    dt: f64,
) -> Result<StepReport3> {
    let policy = match method {
        FaceReconstruction3::LimitedLinear => "linear",
        FaceReconstruction3::CartesianDriftHlld => "drift",
        _ => return Err("unregistered viscosity method".into()),
    };
    if !matches!(n, 8 | 16 | 32)
        || gas.time() != 0.
        || gas.face_reconstruction() != method
        || !(dt.is_finite() && dt > 0.)
    {
        return Err("expected the first registered viscosity interval".into());
    }
    let k0 = 0.018_f64.powi(2) / (GAMMA * (FB * MEAN).powf(GAMMA - 1.));
    for plane in read_planes(gas, n)? {
        let k = heat(plane)? * (GAMMA - 1.) * n as f64 / (plane[0] * n as f64).powf(GAMMA);
        if (k / k0 - 1.).abs() > 1e-10 {
            return Err("wrong opening layer entropy".into());
        }
    }
    let mut out = BufWriter::new(File::create_new(path)?);
    let report = gas.step(dt)?;
    let before = read_planes(gas, n)?;
    let exchange = Exchange::new(&before, k0)?;
    let after = apply(gas, dt, k0, &before, &exchange)?;
    writeln!(
        out,
        "C2_ENTROPY_VISCOSITY_V1 {policy} {n} {dt:.17e} {k0:.17e}"
    )?;
    exchange.write(out, &before, &after)?;
    Ok(report)
}

fn apply(
    gas: &mut PeriodicMhd3,
    dt: f64,
    k0: f64,
    before: &[State],
    exchange: &Exchange,
) -> Result<Vec<State>> {
    let n = before.len();
    // Equal shares on the n^2 actual cell pairs of each interface. Use the
    // fixed-grid impulse hook to refresh primitive states, rates and CFL
    // without advancing the clock or adding unrecorded kinetic work.
    if exchange.right.iter().any(|f| f.lambda > 0.) {
        let count = (n * n) as f64;
        let mut acceleration = Vec::with_capacity(n.pow(3));
        let mut work = Vec::with_capacity(n.pow(3));
        for (index, cell) in gas.cells().iter().enumerate() {
            let (j, e) = exchange.increment(index % n);
            acceleration.push([j / count / (cell.conserved[0] * dt), 0., 0.]);
            work.push(e / count);
        }
        gas.kick_fixed_unmagnetized_gas_with_work(&acceleration, dt, &work)?;
    }
    let after = read_planes(gas, n)?;
    exchange.check(before, &after)?;
    let volume = (n as f64).powi(-3);
    for cell in gas.cells() {
        let bound = k0 * (cell.conserved[0] / volume).powf(GAMMA) * volume / (GAMMA - 1.);
        if heat(cell.conserved)? < (1. - 1e-10) * bound {
            return Err("cell entropy below initial bound after viscosity".into());
        }
    }
    Ok(after)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{coupled, infall};
    use std::fs;

    fn corrected(ex: &Exchange, before: &[State]) -> Vec<State> {
        before
            .iter()
            .enumerate()
            .map(|(i, &[m, x, y, z, energy])| {
                let (j, e) = ex.increment(i);
                [m, x + j, y, z, energy + e]
            })
            .collect()
    }

    #[test]
    fn certified_exchange_conserves_energy_and_momentum_under_a_boost() -> Result<()> {
        // Unequal masses. The only deficit is on the seam's right side.
        let k = GAMMA - 1.;
        let run = |boost: f64| -> Result<_> {
            let before = [(0.25, 0.), (0.5, 1.), (0.125, -0.5), (0.25, -1.)].map(|(m, q)| {
                let v = q + boost;
                let h = if q == 0. { 0.25 - 1. / 256. } else { 1. };
                [m, m * v, 0., 0., h + 0.5 * m * v * v]
            });
            let exchange = Exchange::new(&before, k)?;
            let after = corrected(&exchange, &before);
            exchange.check(&before, &after)?;
            assert!(exchange.right[3].impulse < 0.);
            assert!(exchange.right[0].impulse < 0.);
            assert_eq!(exchange.right[1].impulse, 0.);
            for j in 0..5 {
                let net: f64 = after.iter().zip(before).map(|(b, a)| b[j] - a[j]).sum();
                assert!(net.abs() < 1e-14);
            }
            let mut gains = Vec::new();
            for (i, p) in exchange.planes.iter().enumerate() {
                let gain = heat(after[i])? - p.heat;
                assert!(gain >= p.deficit - 1e-14);
                gains.push(gain);
            }
            assert!(gains[0] > 0. && gains[1] > 0. && gains[3] > 0.);
            Ok((exchange, gains))
        };
        let (base, gains) = run(0.)?;
        let (boosted, other) = run(2.)?;
        for (f, g) in base.right.iter().zip(&boosted.right) {
            assert!((g.impulse - f.impulse).abs() < 1e-14);
            assert!((g.work - f.work - 2. * f.impulse).abs() < 1e-14);
        }
        assert!(gains.iter().zip(other).all(|(x, y)| (x - y).abs() < 1e-14));
        Ok(())
    }

    #[test]
    fn zero_shear_no_op_and_infeasible_deficits() -> Result<()> {
        let k = GAMMA - 1.;
        let mut u = [[0.25, 0., 0., 0., 0.5]; 4];
        let flat = Exchange::new(&u, k)?;
        assert_eq!(corrected(&flat, &u), u);
        assert!(flat.planes.iter().all(|p| p.shear == 0. && p.ratio == 0.));
        u[0][4] = 0.125;
        assert!(Exchange::new(&u, k).is_err());
        u[1][1] = 0.125;
        assert!(Exchange::new(&u, k).is_err());
        u[0][4] = 0.5;
        let smooth = Exchange::new(&u, k)?;
        assert_eq!(corrected(&smooth, &u), u);
        assert!(smooth.right.iter().all(|f| f.lambda == 0.));
        Ok(())
    }

    #[test]
    fn trial_rejects_bad_controls_and_damaged_layers() -> Result<()> {
        for args in [
            "--entropy-viscosity v 8 192 0.0625 --stop-at-step 1",
            "--paired-impulse --entropy-viscosity v 8 192 0.125 --stop-at-step 1",
            "--paired-impulse --entropy-viscosity v 8 192 0.0625 --stop-at-step 2",
            "--paired-impulse --entropy-viscosity v 8 192 0.0625 --stop-at-step 1 resume x",
            "--paired-impulse --entropy-viscosity v --audit-faces f 8 192 0.0625 --stop-at-step 1",
            "--paired-impulse --audit-faces f --entropy-viscosity v 8 192 0.0625 --stop-at-step 1",
            "--paired-impulse --entropy-viscosity restart.chk 8 192 0.0625 --stop-at-step 1",
        ] {
            let args: Vec<_> = args.split_whitespace().map(str::to_owned).collect();
            assert!(infall::run(&args).is_err());
        }
        let u = [0.25, 0., 0., 0., 0.5];
        let cell = u.map(|x| x / 16.);
        uniform(cell, u, 16.)?;
        for j in 0..5 {
            // Opposite errors can leave the plane mean exactly unchanged.
            let mut wrong = cell;
            wrong[j] += 1e-6;
            assert!(uniform(wrong, u, 16.).is_err());
        }
        assert!(face_audit::plane_states(4, &[], &[]).is_err());
        assert!(Exchange::new(&[], 1.).is_err());
        assert!(Exchange::new(&[u; 4], f64::NAN).is_err());
        let ex = Exchange::new(&[u; 4], GAMMA - 1.)?;
        let mut bad = [u; 4];
        bad[1][4] += 1e-5;
        assert!(ex.check(&[u; 4], &bad).is_err());
        bad[1][1] = f64::NAN;
        assert!(Exchange::new(&bad, 1.).is_err());
        Ok(())
    }

    #[test]
    fn first_step_is_isolated_from_native_restarts() -> Result<()> {
        let dir = std::env::temp_dir().join(format!("c2-viscosity-{}", std::process::id()));
        fs::create_dir(&dir)?;
        let file = dir.join("viscosity.dat");
        let model = infall::Slabs {
            trial: Some(infall::Trial::Viscosity(file.clone())),
            paired: true,
            face: FaceReconstruction3::CartesianDriftHlld,
            n: 8,
            eps: 1. / 16.,
        };
        let run = |tail: &str| -> Result<_> {
            let mut args = ["crossing", "8", "64", "192", "0", "--face-work"]
                .map(str::to_owned)
                .to_vec();
            args.extend(tail.split_whitespace().map(str::to_owned));
            let mut trace = Vec::new();
            coupled::run_in(&args, &model, &dir, &mut trace)?;
            Ok(String::from_utf8(trace)?)
        };
        for tail in [
            "",
            "--stop-at-step 2",
            "--stop-at-step 1 resume missing.chk",
            "--checkpoint-steps 1 --stop-at-step 1",
        ] {
            let error = run(tail).unwrap_err();
            assert!(error.to_string().contains("requires a fresh first step"));
        }
        assert!(!file.exists());
        let trace = run("--stop-at-step 1")?;
        assert_eq!(trace.lines().count(), 3);
        assert_eq!(fs::read_dir(&dir)?.count(), 1);
        let receipt = fs::read_to_string(&file)?;
        assert!(receipt.starts_with("C2_ENTROPY_VISCOSITY_V1 drift 8 "));
        assert_eq!(receipt.lines().count(), 4 * 8 + 2);
        assert!(receipt.lines().last().unwrap().starts_with("END 8 "));
        fs::remove_dir_all(&dir)?;
        Ok(())
    }
}
