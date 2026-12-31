//! A shared-clock PM refinement diagnostic with one fixed Gaussian length.
//! See benchmarks/cosmology/nonlinear-clock/late-force/physical/trajectories.
mod box_io;

use cosmology::{FlatLambdaCdm, ParticleMesh};
use std::fs::{File, read_to_string};
use std::io::{BufWriter, Write};

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

fn clock(start: f64, end: f64, cap: f64) -> Result<Vec<f64>> {
    if !(0. < start && start < end && end.is_finite() && cap.is_finite() && cap > 0.) {
        return Err("invalid scale factors or maximum log step".into());
    }
    let mut epochs = vec![start];
    let mut a = start;
    while a < end {
        let next = box_io::ceiling(a, end, cap);
        if next <= a {
            return Err("log step too small to advance".into());
        }
        epochs.push(next);
        a = next;
    }
    Ok(epochs)
}

fn run(args: &[String]) -> Result<()> {
    let [
        input,
        length,
        side,
        omega,
        hubble,
        gravity,
        eps,
        smoothing,
        start,
        cap,
        target,
        out,
    ] = args
    else {
        return Err(concat!(
            "usage: tsc-trajectory [--threads N] INPUT L SIDE OMEGA_M H0 G ",
            "SOFTENING GAUSSIAN_LENGTH START MAX_LOG_STEP TARGET_FILE OUTPUT"
        )
        .into());
    };
    let background = FlatLambdaCdm::new(hubble.parse()?, omega.parse()?, gravity.parse()?)?;
    let start = start.parse()?;
    let targets = box_io::read_epochs(target, start)?;
    let &[end] = targets.as_slice() else {
        return Err("provide a single final epoch".into());
    };
    let epochs = clock(start, end, cap.parse()?)?;
    let csv = read_to_string(input)?;
    let mut lines = csv.lines();
    let columns = box_io::columns(lines.next(), start)?;
    let particles = lines
        .map(|s| box_io::parse_row(s, columns, start))
        .collect::<Result<_>>()?;
    let (particles, _) = ParticleMesh::tsc_trajectory(
        side.parse()?,
        length.parse()?,
        eps.parse()?,
        smoothing.parse()?,
        background,
        &epochs,
        particles,
    )?;
    let mut file = BufWriter::new(File::create_new(out)?);
    writeln!(file, "{}", box_io::SNAPSHOT_COLUMNS)?;
    for p in &particles {
        box_io::write_row(&mut file, p, end)?;
    }
    file.flush()?;
    println!("{epochs:?}");
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    mhd_parallel::run_cli(&args, run)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use cosmology::{ComovingParticle, ComovingSystem};

    fn fixture() -> (FlatLambdaCdm, Vec<ComovingParticle>) {
        let bg = FlatLambdaCdm::new(1.0, 0.308, 1.0).unwrap();
        let m = bg.mean_density_today() / 4.;
        let bodies = [
            (3, m, 0.4, 0.02),
            (1, 2. * m, -0.01, 0.13),
            (2, m, 0.03, -0.05),
        ]
        .map(|(i, m, x, v)| {
            box_io::parse_row(&format!("{i},{m},{x},0.55,0.2,{v},-0.01,0.03"), 8, 1.).unwrap()
        });
        (bg, bodies.to_vec())
    }

    #[test]
    fn nominal_width_matches_the_default_stepper() {
        let (bg, input) = fixture();
        let mut old = ComovingSystem::new(
            bg,
            ParticleMesh::gaussian_split_tsc(32, 1., 0.01).unwrap(),
            1.,
            input.clone(),
        )
        .unwrap();
        let times = clock(1., 1.00030, 0.000078125).unwrap();
        assert_eq!(times.len(), 5);
        assert_eq!(clock(1., 1.00030, 0.0000390625).unwrap().len(), 9);
        for &a in &times[1..] {
            old.step_to(a).unwrap();
        }
        let (p, g) =
            ParticleMesh::tsc_trajectory(32, 1., 0.01, 1.5 / 32., bg, &times, input).unwrap();
        assert_eq!(p, old.particles());
        assert_eq!(g, old.forces());
    }

    #[test]
    fn fixed_width_on_every_kick_including_the_seam() {
        let (bg, input) = fixture();
        let times = [1., 1.00015, 1.0003];
        let width = 1.875 / 32.;
        let measure =
            |a, p| ParticleMesh::initial_tsc_forces(32, 1., 0.01, width, bg, a, p).unwrap();
        let (mut bodies, mut g) = measure(times[0], input.clone());
        for interval in times.windows(2) {
            let (kick, drift, finish) = bg.step_factors(interval[0], interval[1]).unwrap();
            let next = bodies
                .iter()
                .zip(g)
                .map(|(p, f)| {
                    let mut q = p.canonical_momentum();
                    let mut x = p.position();
                    for j in 0..3 {
                        q[j] += kick * f[j];
                        x[j] = (x[j] + drift * q[j]).rem_euclid(1.);
                    }
                    ComovingParticle::from_canonical_momentum(p.id(), p.mass(), x, q).unwrap()
                })
                .collect();
            (bodies, g) = measure(interval[1], next);
            for (p, f) in bodies.iter_mut().zip(&g) {
                let mut q = p.canonical_momentum();
                for j in 0..3 {
                    q[j] += finish * f[j];
                }
                *p = ComovingParticle::from_canonical_momentum(p.id(), p.mass(), p.position(), q)
                    .unwrap();
            }
        }
        let result =
            ParticleMesh::tsc_trajectory(32, 1., 0.01, width, bg, &times, input.clone()).unwrap();
        assert_eq!(result, (bodies, g));
        let nominal =
            ParticleMesh::tsc_trajectory(32, 1., 0.01, 1.5 / 32., bg, &times, input).unwrap();
        assert_ne!(result.0, nominal.0);
    }

    #[test]
    fn invalid_control_is_rejected() {
        let (bg, input) = fixture();
        let run = |width, times: &[f64]| {
            ParticleMesh::tsc_trajectory(32, 1., 0.01, width, bg, times, input.clone())
        };
        for times in [
            &[][..],
            &[1., 1.],
            &[1., 0.5],
            &[1., f64::NAN],
            &[1., f64::INFINITY],
        ] {
            assert!(run(1.5 / 32., times).is_err());
        }
        for width in [1.49 / 32., 0.0625, f64::NAN] {
            assert!(run(width, &[1., 1.001]).is_err());
        }
        assert!(clock(1., 1.1, 1e-100).is_err());
        assert!(clock(1., 1.1, 0.).is_err());
    }
}
