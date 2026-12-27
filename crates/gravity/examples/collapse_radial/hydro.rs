//! Spherical Euler rates for fixed shells, without gravity. Conserved states
//! are shell integrals of mass, radial momentum and total gas energy.
use std::f64::consts::PI;

pub type State = [f64; 3];
const GAMMA: f64 = 5. / 3.;

/// Integral of 4π r² over [i dr, (i+1) dr], without differencing large cubes.
pub fn volume(i: usize, dr: f64) -> f64 {
    let j = i as f64;
    4. * PI * dr.powi(3) * (j * (j + 1.) + 1. / 3.)
}

/// First radial moment divided by volume. The innermost centroid is at 3dr/4.
pub fn center(i: usize, dr: f64) -> f64 {
    let j = i as f64;
    dr * (j + 0.5) * (1. + 1. / (6. * j * (j + 1.) + 2.))
}

fn admissible([rho, v, p]: State) -> bool {
    rho.is_finite() && rho > 0. && v.is_finite() && p.is_finite() && p > 0.
}

/// Recover density, radial velocity (positive outwards) and gas pressure.
pub fn primitive([mass, momentum, energy]: State, i: usize, dr: f64) -> Result<State, String> {
    let vol = volume(i, dr);
    let v = momentum / mass;
    let pressure = (GAMMA - 1.) * ((energy - 0.5 * momentum * v) / vol);
    let w = [mass / vol, v, pressure];
    if dr > 0. && admissible(w) {
        Ok(w)
    } else {
        Err(format!("invalid radial gas state in shell {i}"))
    }
}

fn reflected([rho, v, p]: State) -> State {
    [rho, -v, p]
}

fn sound([rho, _, p]: State) -> f64 {
    (GAMMA * (p / rho)).sqrt()
}

fn speed(w: State) -> f64 {
    w[1].abs() + sound(w)
}

struct Shell {
    inner: State,
    outer: State,
    dp: f64,
}

/// Generalized MC: differentiate the parabola through the three centroids,
/// then bound the extrapolation to each physical face by the neighbour jump.
fn reconstruct(w: &[State], i: usize, dr: f64) -> Result<Shell, String> {
    let x = center(i, dr);
    let a = i as f64 * dr;
    let b = (i + 1) as f64 * dr;
    let (left, dl) = if i == 0 {
        (reflected(w[i]), 2. * x)
    } else {
        (w[i - 1], x - center(i - 1, dr))
    };
    let (right, dright) = if i + 1 == w.len() {
        (reflected(w[i]), 2. * (b - x))
    } else {
        (w[i + 1], center(i + 1, dr) - x)
    };
    let slope: State = std::array::from_fn(|k| {
        let l = w[i][k] - left[k];
        let r = right[k] - w[i][k];
        if l == 0. || r == 0. || l.is_sign_positive() != r.is_sign_positive() {
            return 0.;
        }
        let central = (dright * (l / dl) + dl * (r / dright)) / (dl + dright);
        central
            .abs()
            .min(l.abs() / (x - a))
            .min(r.abs() / (b - x))
            .copysign(l)
    });
    let trace = |r: f64| std::array::from_fn(|k| w[i][k] + slope[k] * (r - x));
    let inner = trace(a);
    let outer = trace(b);
    if !admissible(inner) || !admissible(outer) || !slope.iter().all(|s| s.is_finite()) {
        return Err(format!("invalid radial trace in shell {i}"));
    }
    Ok(Shell {
        inner,
        outer,
        dp: slope[2],
    })
}

/// Conserved densities and flux densities in the increasing-r direction.
fn euler([rho, v, p]: State) -> (State, State) {
    let m = rho * v;
    let e = p / (GAMMA - 1.) + 0.5 * m * v;
    ([rho, m, e], [m, m * v + p, (e + p) * v])
}

/// HLLC with outer speeds bounding both acoustic fans. Use the two-wave
/// flux when the contact construction has no admissible intermediate pair.
fn riemann(l: State, r: State) -> State {
    let (ul, fl) = euler(l);
    let (ur, fr) = euler(r);
    let sl = (l[1] - sound(l)).min(r[1] - sound(r));
    let sr = (l[1] + sound(l)).max(r[1] + sound(r));
    if sl >= 0. {
        return fl;
    }
    if sr <= 0. {
        return fr;
    }
    let kl = l[0] * (sl - l[1]);
    let kr = r[0] * (sr - r[1]);
    let sm = (r[2] - l[2] + kl * l[1] - kr * r[1]) / (kl - kr);
    if sl < sm && sm < sr {
        let star = |[rho, v, p]: State, e: f64, s: f64| {
            let d = rho * (s - v) / (s - sm);
            let ps = p + rho * (s - v) * (sm - v);
            let es = ((s - v) * e - p * v + ps * sm) / (s - sm);
            if admissible([d, sm, ps]) && es.is_finite() && es > 0.5 * d * sm * sm {
                Some([d * sm, d * sm * sm + ps, (es + ps) * sm])
            } else {
                None
            }
        };
        if let (Some(a), Some(b)) = (star(l, ul[2], sl), star(r, ur[2], sr)) {
            return if sm >= 0. { a } else { b };
        }
    }
    std::array::from_fn(|k| (sr * fl[k] - sl * fr[k] + sl * sr * (ur[k] - ul[k])) / (sr - sl))
}

/// Symmetric Riemann problem at a fixed reflecting wall. The velocity is
/// directed toward the wall. A sufficiently fast recession leaves vacuum.
fn wall([rho, v, p]: State) -> State {
    let c = sound([rho, v, p]);
    let pressure = if v >= 0. {
        let z = (GAMMA + 1.) * v / 4.;
        p + rho * v * (z + c.hypot(z))
    } else if v <= -2. * c / (GAMMA - 1.) {
        0.
    } else {
        // 2γ/(γ−1) = 5 for this gas.
        p * (1. + (GAMMA - 1.) * v / (2. * c)).powi(5)
    };
    [0., pressure, 0.]
}

/// One shared flux per interface. Returns integrated rates, the n+1 signed
/// mass rates through the spherical faces, and the CFL-one step before any
/// additional source or time-integrator constraints.
pub fn rates(u: &[State], dr: f64) -> Result<(Vec<State>, Vec<f64>, f64), String> {
    if u.is_empty() || !dr.is_finite() || dr <= 0. {
        return Err("invalid radial grid".into());
    }
    let w = u
        .iter()
        .enumerate()
        .map(|(i, &q)| primitive(q, i, dr))
        .collect::<Result<Vec<_>, _>>()?;
    let cells = (0..w.len())
        .map(|i| reconstruct(&w, i, dr))
        .collect::<Result<Vec<_>, _>>()?;
    let mut du = Vec::with_capacity(u.len());
    let mut mass = Vec::with_capacity(u.len() + 1);
    mass.push(0.);
    let mut dt = f64::INFINITY;
    let mut inner = wall(reflected(cells[0].inner));
    let mut a = 0.;
    let mut inner_speed = speed(cells[0].inner);
    for (i, cell) in cells.iter().enumerate() {
        let b = 4. * PI * ((i + 1) as f64 * dr).powi(2);
        let vol = volume(i, dr);
        let mut outer_speed = speed(cell.outer);
        let outer = if let Some(next) = cells.get(i + 1) {
            outer_speed = outer_speed.max(speed(next.inner));
            riemann(cell.outer, next.inner)
        } else {
            wall(cell.outer)
        };
        let signal = speed(w[i]).max(inner_speed).max(outer_speed);
        let limit = vol / (b * signal);
        let transfer = b * outer[0];
        // ∫ p dA = [A p] − ∫ A dp. The latter integral is V times
        // the pressure slope. Cancel the pressure terms before scaling.
        let change = [
            mass[i] - transfer,
            a * (inner[1] - cell.inner[2]) - b * (outer[1] - cell.outer[2]) - vol * cell.dp,
            a * inner[2] - b * outer[2],
        ];
        if !change.iter().all(|q| q.is_finite()) || !limit.is_finite() || limit <= 0. {
            return Err(format!("invalid radial flux or CFL in shell {i}"));
        }
        dt = dt.min(limit);
        mass.push(transfer);
        du.push(change);
        inner = outer;
        inner_speed = outer_speed;
        a = b;
    }
    Ok((du, mass, dt))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn shell(i: usize, dr: f64, w: State) -> State {
        euler(w).0.map(|q| q * volume(i, dr))
    }

    #[test]
    fn shell_moments_and_linear_pressure() -> Result<(), String> {
        let dr = 1. / 16.;
        let mut vol = 0.;
        let mut moment = 0.;
        let mut u = Vec::new();
        for i in 0..16 {
            let x = center(i, dr);
            vol += volume(i, dr);
            moment += x * volume(i, dr);
            u.push(shell(i, dr, [1., 0., 1. + 0.25 * x]));
        }
        assert_eq!(center(0, dr), 0.75 * dr);
        assert!((vol - 4. * PI / 3.).abs() < 1e-14);
        assert!((moment - PI).abs() < 1e-14);
        // Exclude the two boundary stencils where the even ghost pressure
        // deliberately interrupts this non-reflecting linear profile.
        let (du, _, _) = rates(&u, dr)?;
        for (i, q) in du.iter().enumerate().take(14).skip(2) {
            assert!((q[1] / volume(i, dr) + 0.25).abs() < 1e-12);
        }
        Ok(())
    }

    #[test]
    fn equilibrium_and_stationary_contact() -> Result<(), String> {
        let dr = 0.125;
        // E/V = 1 gives exactly the same recovered pressure in every shell.
        for contrast in [1., 0.125] {
            let u: Vec<_> = (0..8)
                .map(|i| {
                    let vol = volume(i, dr);
                    [vol * if i < 4 { 1. } else { contrast }, 0., vol]
                })
                .collect();
            let (du, mass, dt) = rates(&u, dr)?;
            assert_eq!(du, vec![[0.; 3]; 8]);
            assert_eq!(mass, vec![0.; 9]);
            if contrast == 1. {
                let c = (GAMMA * (GAMMA - 1.)).sqrt();
                assert!((dt - dr / (3. * c)).abs() < 1e-15);
            }
        }
        Ok(())
    }

    #[test]
    fn reflection_and_radial_mass_flux() -> Result<(), String> {
        let dr = 0.125;
        let w: Vec<_> = (0..8).map(|i| [1., center(i, dr) / 2., 0.6]).collect();
        let origin = reconstruct(&w, 0, dr)?;
        assert!(origin.inner[1].abs() < 1e-15);
        assert!((origin.outer[1] - dr / 2.).abs() < 1e-15);
        assert_eq!(reflected([2., 1., 3.]), [2., -1., 3.]);
        let u: Vec<_> = w
            .iter()
            .enumerate()
            .map(|(i, &q)| shell(i, dr, q))
            .collect();
        let (du, mass, _) = rates(&u, dr)?;
        assert_eq!(mass[0], 0.);
        assert_eq!(mass[8], 0.);
        assert!((mass[1] / volume(0, dr) - 1.5).abs() < 1e-13);
        for i in 0..u.len() {
            assert_eq!(du[i][0], mass[i] - mass[i + 1]);
        }
        assert!(du[7][1] < 0.);
        for k in [0, 2] {
            assert!(du.iter().map(|q| q[k]).sum::<f64>().abs() < 1e-13);
        }
        Ok(())
    }

    #[test]
    fn riemann_upwind_and_rarefaction() {
        let l = [1., 3., 0.6];
        let r = [2., 2., 1.2];
        assert_eq!(riemann(l, r), euler(l).1);
        assert_eq!(riemann(reflected(r), reflected(l)), euler(reflected(l)).1);
        // A symmetric separating pair with inadmissible HLLC pressure gives
        // the two-wave flux (0, p - ρ c |v|, 0).
        let out = [1., 4., 0.6];
        let flux = riemann(reflected(out), out);
        assert_eq!(flux[0], 0.);
        assert_eq!(flux[2], 0.);
        assert!((flux[1] + 3.4).abs() < 1e-14);
        assert_eq!(wall(reflected(out)), [0.; 3]);
        let compressed = wall([1., 0.5, 0.6]);
        assert!(compressed[1] > 0.6);
        assert_eq!(compressed[0], 0.);
        assert_eq!(compressed[2], 0.);
        assert!((wall([1., -1., 0.6])[1] - 0.6 * (2_f64 / 3.).powi(5)).abs() < 1e-15);
    }

    #[test]
    fn reject_invalid_thermal_states() {
        assert!(rates(&[], 1.).is_err());
        for dr in [0., -1., f64::NAN, f64::INFINITY] {
            assert!(rates(&[[1., 0., 1.]], dr).is_err());
        }
        for q in [
            [0., 0., 1.],
            [1., 2., 2.],
            [1., 2., 1.],
            [1., f64::NAN, 1.],
            [1., 0., f64::INFINITY],
        ] {
            assert!(primitive(q, 0, 1.).is_err());
            assert!(rates(&[q], 1.).is_err());
        }
    }
}
