//! Vertical profiles for the optional dust measurement. Approximate a
//! cell by a uniform column of height V^(1/3) about its gas centroid.
//! The walls clip this interval, without losing either mass or volume.
//! The velocity is the dust's own vertical velocity in the simulation
//! frame. The shear boost changes only the azimuthal component.
use super::{DiscBox, HEIGHT, ROW, peers};
use std::{
    fs::{self, File},
    io::{self, ErrorKind, Write},
    path::Path,
};

const BINS: usize = 61;
const HEADER: &str = "step\ttime\tbin\tz\tvolume\tgas_mass\tdust_mass\tvolume_w\tdust_w";

pub(super) struct Options {
    pub dust: Option<(f64, f64)>,
    pub flux: bool,
}

pub(super) fn options(rest: &[String]) -> Result<Options, Box<dyn std::error::Error>> {
    let (stokes, ratio, flux) = match rest {
        [] => {
            return Ok(Options {
                dust: None,
                flux: false,
            });
        }
        [s, r] => (s, r, false),
        [s, r, flag] if flag == "--dust-flux" => (s, r, true),
        _ => {
            return Err(
                "the dust needs STOKES and RATIO, optionally followed by --dust-flux".into(),
            );
        }
    };
    let (s, r): (f64, f64) = (stokes.parse()?, ratio.parse()?);
    if flux && !(s > 0. && s.is_finite() && r > 0. && r.is_finite()) {
        return Err("--dust-flux needs positive finite STOKES and RATIO".into());
    }
    Ok(Options {
        dust: Some((s, r)),
        flux,
    })
}

fn invalid(message: &'static str) -> io::Error {
    io::Error::new(ErrorKind::InvalidData, message)
}

// Keep a compensation for each moment, particularly the signed fluxes.
#[derive(Clone, Copy, Default)]
struct Bin {
    sums: [f64; 5],
    errors: [f64; 5],
}

impl Bin {
    fn add(&mut self, values: [f64; 5], fraction: f64) {
        for (k, value) in values.into_iter().enumerate() {
            let term = fraction * value - self.errors[k];
            let next = self.sums[k] + term;
            self.errors[k] = (next - self.sums[k]) - term;
            self.sums[k] = next;
        }
    }
}

fn deposit(
    bins: &mut [Bin; BINS],
    z: f64,
    volume: f64,
    gas: f64,
    dust: f64,
    w: f64,
) -> io::Result<()> {
    // Grains::velocity returns zero for empty cells. That convention would
    // bias the volume mean, so this diagnostic rejects a missing velocity.
    let values = [volume, gas, dust, volume * w, dust * w];
    if !(0. ..=HEIGHT).contains(&z)
        || volume <= 0.
        || gas <= 0.
        || dust <= 0.
        || !values.iter().all(|v| v.is_finite())
    {
        return Err(invalid(
            "dust flux requires finite data and positive cell volume and masses",
        ));
    }
    let half = 0.5 * volume.cbrt();
    let low = (z - half).max(0.);
    let high = (z + half).min(HEIGHT);
    if high <= low {
        return Err(invalid("unresolved vertical cell interval"));
    }
    let index = |height: f64| (height / HEIGHT * BINS as f64).floor() as usize;
    let first = index(low).min(BINS - 1);
    let last = index(high).min(BINS - 1);
    // Cumulative fractions make the final bin take the entire remainder.
    let mut previous = 0.;
    for (j, bin) in bins[first..=last].iter_mut().enumerate() {
        let edge = (first + j + 1) as f64 * HEIGHT / BINS as f64;
        let through = if first + j == last {
            1.
        } else {
            ((edge - low) / (high - low)).clamp(0., 1.)
        };
        if through > previous {
            bin.add(values, through - previous);
        }
        previous = through;
    }
    Ok(())
}

fn table(disc: &DiscBox, step: u64) -> io::Result<Vec<u8>> {
    let gas = &disc.gas;
    let dust = disc
        .dust
        .as_ref()
        .ok_or_else(|| invalid("missing dust fluid"))?;
    if step > 99_999_999
        || disc.time != step as f64 * ROW
        || gas.domain.width[2] != HEIGHT
        || gas.domain.periodic != [true, true, false]
        || gas.part().is_some()
        || gas.is_empty()
        || gas.sites.len() != gas.len()
        || gas.mesh.shapes.len() != gas.len()
        || dust.cells.len() != gas.len()
    {
        return Err(invalid(
            "invalid dust flux cadence, domain or united cell inventory",
        ));
    }
    let mut bins = [Bin::default(); BINS];
    for (i, grains) in dust.cells.iter().enumerate() {
        deposit(
            &mut bins,
            gas.center(i)[2],
            gas.mesh.shapes[i].volume,
            gas.cells[i].mass,
            grains.mass,
            grains.velocity()[2],
        )?;
    }
    let mut out = Vec::with_capacity(BINS * 180);
    writeln!(out, "{HEADER}")?;
    for (j, bin) in bins.iter().enumerate() {
        let z = (j as f64 - 30.) * HEIGHT / BINS as f64;
        write!(out, "{step}\t{:.17e}\t{j}\t{z:.17e}", disc.time)?;
        for value in bin.sums {
            if !value.is_finite() {
                return Err(invalid("nonfinite accumulated dust flux"));
            }
            write!(out, "\t{value:.17e}")?;
        }
        writeln!(out)?;
    }
    Ok(out)
}

fn publish(disc: &DiscBox, folder: &Path, step: u64) -> io::Result<()> {
    let bytes = table(disc, step)?;
    let path = folder.join(format!("dust-{step:08}.tsv"));
    match File::create_new(&path) {
        Ok(mut file) => file.write_all(&bytes),
        // A restart may repeat measurements made since the last checkpoint.
        // Reuse only an identical regular file, without ever truncating it.
        Err(error) if error.kind() == ErrorKind::AlreadyExists => {
            let meta = fs::symlink_metadata(&path)?;
            if meta.is_file() && meta.len() == bytes.len() as u64 && fs::read(&path)? == bytes {
                Ok(())
            } else {
                Err(error)
            }
        }
        Err(error) => Err(error),
    }
}

/// All ranks enter after DiscBox::unite. Only the writer reads the cells.
pub(super) fn record(disc: &DiscBox, folder: &Path, step: u64) -> io::Result<()> {
    let result = if peers::current().is_none_or(|p| p.rank() == 0) {
        publish(disc, folder, step)
    } else {
        Ok(())
    };
    let accepted = peers::agree(result.is_ok());
    result?;
    if !accepted {
        return Err(io::Error::other("rank zero could not record the dust flux"));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_sim::{
        disc::{Limits, Orbit, Physics},
        dust::{Dust, Stopping},
        gas::{Gas, Motion, Primitive, TRACERS},
    };
    use mhd_parallel::peers::local;

    fn fixture() -> DiscBox {
        let orbit = Orbit {
            rate: 1.,
            shear: 1.5,
        };
        let domain = orbit.domain([4., 4., HEIGHT], true);
        let sites = (0..64)
            .map(|i| {
                [
                    (i % 4) as f64 + 0.5,
                    (i / 4 % 4) as f64 + 0.5,
                    1.5 * ((i / 16) as f64 + 0.5),
                ]
            })
            .collect();
        let gas = Gas::new(domain, 5. / 3., Motion::Flow, sites, |x| Primitive {
            density: 1. + x[2] / 8.,
            velocity: [0., 0., 13.],
            pressure: 1.,
            tracers: [0.; TRACERS],
        })
        .unwrap();
        let dust = Dust::new(&gas, Stopping::Constant(0.5), |[x, _, z]| {
            (0.25 + 0.02 * z, [0., 0., z - 3. + x / 4.])
        });
        let limits = Limits {
            courant: 0.3,
            longest: 0.05,
            fall: 0.05,
        };
        DiscBox::from_fluids(orbit, limits, Physics::NONE, gas, Some(dust)).unwrap()
    }

    fn close(x: f64, expected: f64) {
        assert!(
            (x - expected).abs() < 2e-13 * expected.abs().max(1.),
            "{x} vs {expected}"
        );
    }

    #[test]
    fn interfaces_and_walls_conserve_every_weight() -> io::Result<()> {
        let wall = (HEIGHT / BINS as f64) / 0.125;
        for (z, h, first, left) in [
            (30. * HEIGHT / BINS as f64, 0.0625_f64, 29, 0.5),
            (0., 0.25, 0, wall),
            (HEIGHT, 0.25, BINS - 2, 1. - wall),
        ] {
            let mut bins = [Bin::default(); BINS];
            let volume = h.powi(3);
            deposit(&mut bins, z, volume, 2., 0.25, -2.)?;
            for (i, bin) in bins.iter().enumerate() {
                let fraction = if i == first {
                    left
                } else if i == first + 1 {
                    1. - left
                } else {
                    assert_eq!(bin.sums, [0.; 5]);
                    continue;
                };
                for (value, total) in
                    bin.sums
                        .into_iter()
                        .zip([volume, 2., 0.25, -2. * volume, -0.5])
                {
                    close(value, fraction * total);
                }
            }
        }
        Ok(())
    }

    #[test]
    fn vertical_moments_use_grain_velocity() -> io::Result<()> {
        let mut disc = fixture();
        disc.time = 7. * ROW;
        disc.steps = 42;
        // A nonzero site-to-centroid displacement distinguishes the two.
        disc.gas.mesh.shapes[0].center[2] += 0.09;
        let before = disc.to_bytes();
        let data = String::from_utf8(table(&disc, 7)?).unwrap();
        assert_eq!(before, disc.to_bytes());
        let mut lines = data.lines();
        assert_eq!(
            lines.next(),
            Some("step\ttime\tbin\tz\tvolume\tgas_mass\tdust_mass\tvolume_w\tdust_w")
        );
        let grains = &disc.dust.as_ref().unwrap().cells;
        let mut totals = [0.; 5];
        let mut empty = 0;
        for j in 0..BINS {
            let cols: Vec<f64> = lines
                .next()
                .unwrap()
                .split('\t')
                .map(|s| s.parse().unwrap())
                .collect();
            assert_eq!(cols.len(), 9);
            assert_eq!(
                cols[..4],
                [7., disc.time, j as f64, (j as f64 - 30.) * 6. / 61.]
            );
            let (lo, hi) = (j as f64 * 6. / 61., (j + 1) as f64 * 6. / 61.);
            let mut expected = [0.; 5];
            for (i, g) in grains.iter().enumerate() {
                let (v, m) = (disc.gas.mesh.shapes[i].volume, disc.gas.cells[i].mass);
                let z = disc.gas.center(i)[2];
                let half = v.cbrt() / 2.;
                let (a, b) = ((z - half).max(0.), (z + half).min(6.));
                let overlap = (b.min(hi) - a.max(lo)).max(0.) / (b - a);
                let values = [v, m, g.mass, v * g.momentum[2] / g.mass, g.momentum[2]];
                for k in 0..5 {
                    expected[k] += overlap * values[k];
                }
            }
            if expected[0] == 0. {
                empty += 1;
                assert_eq!(cols[4..], [0.; 5]);
            }
            for k in 0..5 {
                close(cols[k + 4], expected[k]);
                totals[k] += cols[k + 4];
            }
        }
        assert!(lines.next().is_none() && empty > 0);
        close(totals[0], 4. * 4. * HEIGHT);
        close(totals[1], disc.gas.cells.iter().map(|q| q.mass).sum());
        close(totals[2], grains.iter().map(|g| g.mass).sum());
        close(totals[4], grains.iter().map(|g| g.momentum[2]).sum());
        // A radial image changes the azimuthal velocity only.
        disc.gas.sites[0][0] += disc.gas.domain.width[0];
        disc.dust.as_mut().unwrap().cells[0].momentum[1] += 2.;
        assert_eq!(table(&disc, 7)?, data.as_bytes());
        Ok(())
    }

    #[test]
    fn invalid_data_and_metadata_leave_no_record() -> io::Result<()> {
        let mut bins = [Bin::default(); BINS];
        for [z, v, m, d, w] in [
            [f64::NAN, 1., 1., 1., 0.],
            [6.1, 1., 1., 1., 0.],
            [2., 0., 1., 1., 0.],
            [2., 1., -1., 1., 0.],
            [2., 1., 1., 0., 0.],
            [2., 1., 1., 1., f64::INFINITY],
        ] {
            assert!(deposit(&mut bins, z, v, m, d, w).is_err());
        }
        assert!(bins.iter().all(|bin| bin.sums == [0.; 5]));
        let dir = std::env::temp_dir().join(format!("openmhd-dust-invalid-{}", std::process::id()));
        fs::create_dir(&dir)?;
        let mut disc = fixture();
        assert!(publish(&disc, &dir, 1).is_err());
        disc.time = 100_000_000. * ROW;
        assert!(publish(&disc, &dir, 100_000_000).is_err());
        disc.time = 0.;
        disc.gas.domain.periodic[2] = true;
        assert!(publish(&disc, &dir, 0).is_err());
        disc.gas.domain.periodic[2] = false;
        disc.dust.as_mut().unwrap().cells[0].mass = 0.;
        assert!(publish(&disc, &dir, 0).is_err());
        disc.dust.as_mut().unwrap().cells.pop();
        assert!(publish(&disc, &dir, 0).is_err());
        disc.dust = None;
        assert!(publish(&disc, &dir, 0).is_err());
        assert_eq!(fs::read_dir(&dir)?.count(), 0);
        fs::remove_dir(dir)
    }

    #[test]
    fn dust_flux_is_a_final_opt_in() {
        let parse = |text: &str| {
            options(
                &text
                    .split_whitespace()
                    .map(str::to_owned)
                    .collect::<Vec<_>>(),
            )
        };
        let bare = parse("").unwrap();
        assert!(!bare.flux && bare.dust.is_none());
        let old = parse("0.01 0.02").unwrap();
        assert!(!old.flux && old.dust == Some((0.01, 0.02)));
        let enabled = parse("0.01 0.02 --dust-flux").unwrap();
        assert!(enabled.flux && enabled.dust == old.dust);
        for bad in [
            "--dust-flux",
            "0.01 --dust-flux",
            "--dust-flux 0.01 0.02",
            "0.01 0.02 --dust-flux --dust-flux",
            "0.01 0.02 --other",
            "0.01 0 --dust-flux",
            "NaN 0.02 --dust-flux",
            "-1 0.02 --dust-flux",
        ] {
            assert!(parse(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn root_only_output_and_replay() -> io::Result<()> {
        let dir = std::env::temp_dir().join(format!("openmhd-dust-replay-{}", std::process::id()));
        fs::create_dir(&dir)?;
        let disc = fixture();
        let skipped = dir.join("no-such-directory");
        let run = || {
            local::run(2, |rank| {
                record(&disc, if rank == 0 { &dir } else { &skipped }, 0).is_ok()
            })
        };
        assert_eq!(run(), [true, true]);
        let path = dir.join("dust-00000000.tsv");
        assert_eq!(fs::read(&path)?, table(&disc, 0)?);
        assert_eq!(run(), [true, true]);
        assert_eq!(fs::read_dir(&dir)?.count(), 1);
        fs::write(&path, "other run\n")?;
        assert_eq!(run(), [false, false]);
        assert_eq!(fs::read(&path)?, b"other run\n");
        fs::remove_dir_all(dir)
    }
}
