//! Growing and stable magnetic waves in a sheared orbit, without variation
//! along the orbit. See benchmarks/m4/orbital-wave.
use mhd_core::{IdealGas, Vec3};
use mhd_vector_pot::benchmarks::harmonic::cell_harmonic;
use mhd_vector_pot::moving3::{
    CellState3, CoupledMethods3, FaceReconstruction3, InductionCorrection3,
    MagneticReconstruction3, Model3, OrbitalShear3, PeriodicMhd3, Result, midpoint::MeshMotionLaw3,
};
use moving_mesh::parallel;
use moving_mesh::three_d::{
    Boundary3, CellRef3, Domain3, FaceKey3, Generator3, Image3, ValidatedGeometry3,
    fit::SampleKey3, kinetic::clock::DyadicClock3,
};
use std::collections::BTreeSet;
use std::f64::consts::TAU;
use std::time::Instant;

const ORBIT: OrbitalShear3 = OrbitalShear3 {
    rate: 1.,
    shear: 1.5,
};
const GAMMA: f64 = 5. / 3.;
/// Sound speed 1/4 at unit density. The wave is incompressible, so this only
/// sets the step limit and the size of second-order terms.
const PRESSURE: f64 = 0.0625 / GAMMA;
/// Alfvén frequency of one wavelength in the box: the fastest growth.
const ALFVEN2: f64 = 15. / 16.;
const AMPLITUDE: f64 = 1e-3;
const STREAM: f64 = 0.25;

/// Velocity (sine) and field (cosine) amplitudes along x and y.
type Mode = [f64; 4];

struct Wave {
    turns: usize,
    field: f64,
}

impl Wave {
    fn new(turns: usize) -> Self {
        Self {
            turns,
            field: ALFVEN2.sqrt() / TAU,
        }
    }

    fn frequency(&self) -> f64 {
        TAU * self.turns as f64 * self.field
    }

    /// Squared growth rate of the faster branch. Negative for a stable wave.
    fn growth2(&self) -> f64 {
        let w2 = self.frequency().powi(2);
        let half = 0.5 * (2. * (2. - ORBIT.shear) + 2. * w2);
        -half + (half * half - w2 * (w2 - 2. * ORBIT.shear)).sqrt()
    }

    fn rate(&self, y: Mode) -> Mode {
        let w = self.frequency();
        [
            2. * y[1] - w * y[2],
            (ORBIT.shear - 2.) * y[0] - w * y[3],
            w * y[0],
            w * y[1] - ORBIT.shear * y[2],
        ]
    }

    fn start(&self) -> Mode {
        let growth2 = self.growth2();
        let w = self.frequency();
        if growth2 > 0. {
            let g = growth2.sqrt();
            let y = 0.5 * (g + w * w / g);
            let bx = w / g;
            [1., y, bx, (w * y - ORBIT.shear * bx) / g].map(|x| AMPLITUDE * x)
        } else {
            [AMPLITUDE, 0., 0., 0.]
        }
    }

    /// Linear solution, integrated far below the errors of the mesh.
    fn mode(&self, time: f64) -> Mode {
        let steps = 4096;
        let h = time / steps as f64;
        let mut y = self.start();
        for _ in 0..steps {
            let at = |k: Mode, s: f64| self.rate(std::array::from_fn(|i| y[i] + s * k[i]));
            let a = at([0.; 4], 0.);
            let b = at(a, 0.5 * h);
            let c = at(b, 0.5 * h);
            let d = at(c, h);
            y = std::array::from_fn(|i| y[i] + h / 6. * (a[i] + 2. * (b[i] + c[i]) + d[i]));
        }
        y
    }

    fn averages(&self, g: &ValidatedGeometry3, i: CellRef3, shift: f64, m: usize) -> [f64; 2] {
        let cell = g.cell(i).expect("cell of this mesh");
        let k = (m * self.turns) as f64;
        let turns = k * (cell.generator.position[2] - shift);
        cell_harmonic(g, i, [0., 0., k], turns)
            .expect("bounded harmonic")
            .0
            .map(|x| x / cell.volume)
    }

    fn state(
        &self,
        g: &ValidatedGeometry3,
        i: CellRef3,
        stream: f64,
    ) -> Result<(CellState3, Vec3)> {
        let cell = g.cell(i)?;
        let [sine, cosine] = self.averages(g, i, 0., 1);
        let twice = self.averages(g, i, 0., 2)[1];
        let y = self.start();
        let energy = PRESSURE / (GAMMA - 1.)
            + 0.5 * (stream * stream + self.field * self.field)
            + 0.25 * (y[0] * y[0] + y[1] * y[1]) * (1. - twice)
            + 0.25 * (y[2] * y[2] + y[3] * y[3]) * (1. + twice);
        let k = TAU * self.turns as f64;
        let phase = k * (cell.generator.position[2] + cell.centroid_offset[2]);
        Ok((
            CellState3 {
                conserved: [1., y[0] * sine, y[1] * sine, stream, energy].map(|q| q * cell.volume),
                potential: [y[3], -y[2], 0.].map(|b| b * phase.sin() / k),
                phi: 0.,
            },
            [y[2] * cosine, y[3] * cosine, self.field],
        ))
    }
}

fn mix(mut z: u64) -> u64 {
    z = z.wrapping_add(0x9e37_79b9_7f4a_7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    z ^ (z >> 31)
}

/// Lattice points moved by at most `jitter` widths along each axis.
fn sites(n: usize, jitter: f64) -> Vec<Generator3> {
    (0..n.pow(3))
        .map(|i| Generator3 {
            id: SampleKey3::from_words(501, i as u64 + 1, Image3::ZERO).owner,
            position: std::array::from_fn(|k| {
                let j = [i / (n * n), i / n % n, i % n][k];
                let unit = (mix((i * 3 + k) as u64) >> 11) as f64 / (1_u64 << 53) as f64;
                (j as f64 + 0.5 + 2. * jitter * (unit - 0.5)) / n as f64
            }),
            winding: Image3::ZERO,
        })
        .collect()
}

fn keys(gas: &PeriodicMhd3) -> BTreeSet<FaceKey3> {
    gas.geometry().faces().iter().map(|f| f.key).collect()
}

/// Amplitudes projected on the wave, and L1 errors of the velocity and field
/// components over the L1 size of the exact velocity or field wave.
fn measure(wave: &Wave, gas: &PeriodicMhd3, stream: f64) -> Result<(Mode, Mode, Mode)> {
    let exact = wave.mode(gas.time());
    let g = gas.geometry();
    let (mut seen, mut errors) = ([0.; 4], [0.; 4]);
    let (mut norm, mut length) = ([0.; 4], [0.; 4]);
    for (i, (cell, b)) in gas.cells().iter().zip(gas.field()).enumerate() {
        let volume = g.cells()[i].volume;
        let [sine, cosine] = wave.averages(g, g.cell_ref(i)?, stream * gas.time(), 1);
        let q = &cell.conserved;
        let values = [q[1] / q[0], q[2] / q[0], b[0], b[1]];
        for (k, value) in values.into_iter().enumerate() {
            let shape = if k < 2 { sine } else { cosine };
            seen[k] += volume * value * shape;
            norm[k] += volume * shape * shape;
            length[k] += volume * shape.abs();
            errors[k] += volume * (value - exact[k] * shape).abs();
        }
    }
    let size = [exact[0].hypot(exact[1]), exact[2].hypot(exact[3])].map(|x| x.max(AMPLITUDE));
    Ok((
        exact,
        std::array::from_fn(|k| seen[k] / norm[k]),
        std::array::from_fn(|k| errors[k] / (size[k / 2] * length[k])),
    ))
}

/// Mass and momentum along the axis. Only these have no orbital source.
fn totals(gas: &PeriodicMhd3) -> [f64; 2] {
    let sum = |k: usize| gas.cells().iter().map(|c| c.conserved[k]).sum();
    [sum(0), sum(3)]
}

fn row(y: Mode) -> String {
    y.map(|x| format!("{x:.6e}")).join(" ")
}

fn run(args: &[String]) -> Result<()> {
    let [turns, motion, n, intervals, level, end, threads] = args else {
        return Err(
            "usage: orbital-wave TURNS through|flow|fixed N INTERVALS LEVEL END THREADS".into(),
        );
    };
    let (n, intervals): (usize, usize) = (n.parse()?, intervals.parse()?);
    let (level, end): (u8, f64) = (level.parse()?, end.parse()?);
    let wave = Wave::new(turns.parse()?);
    let (follow, stream, jitter) = match motion.as_str() {
        "through" => (false, 0., 0.15),
        "flow" => (true, STREAM, 0.15),
        "fixed" => (false, 0., 0.),
        _ => return Err("unknown mesh motion".into()),
    };
    parallel::with_threads(threads.parse()?, || -> Result<()> {
        let sites = sites(n, jitter);
        let speed = |x: Vec3| -> Vec3 {
            match motion.as_str() {
                "through" => std::array::from_fn(|k| 0.05 * (TAU * x[(k + 1) % 3]).sin()),
                _ => [0., 0., stream],
            }
        };
        let mut gas = PeriodicMhd3::from_conserved_integrals_with_projected_field(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
            sites.iter().map(|g| (g.id, speed(g.position))).collect(),
            Model3 {
                eos: IdealGas::new(GAMMA)?,
                mean_field: [0., 0., wave.field],
                reference_velocity: [0., 0., stream],
                field_scale: 1.,
            },
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetricCompact,
                face: FaceReconstruction3::CompactCellAverages,
                correction: InductionCorrection3::MeshScaledResidualLattice,
                ..CoupledMethods3::default()
            },
            |g, i| wave.state(g, i, stream),
        )?;
        println!(
            "WAVE {turns} {motion} {n} growth2 {:.12e} limit {:.5}",
            wave.growth2(),
            gas.timestep_limit()
        );
        let start = totals(&gas);
        let clock = Instant::now();
        let (mut changes, mut worst, mut least) = (0, [0_f64; 2], f64::INFINITY);
        for index in 0..=intervals {
            if index > 0 {
                let origin = gas.time();
                let step = end * index as f64 / intervals as f64 - origin;
                gas.orbit_synchronized_mhd(ORBIT, 0.5 * step)?;
                let window = DyadicClock3::new(origin, step, 1.)?;
                if follow {
                    gas = gas
                        .with_midpoint_velocity(window, MeshMotionLaw3::CentroidRegularized)?
                        .0;
                }
                let before = keys(&gas);
                let mut branch = gas.sampled_coarse_branch(level, window)?;
                while let Some(step) = branch.advance()? {
                    for stage in [&step.report.predictor, &step.report.corrector] {
                        worst[0] = worst[0].max(stage.max_gcl_residual);
                        worst[1] = worst[1].max(stage.solve.true_residual);
                        least = least.min(stage.min_pressure);
                    }
                }
                gas = branch.finish()?;
                changes += keys(&gas).difference(&before).count();
                gas.orbit_synchronized_mhd(ORBIT, 0.5 * step)?;
            }
            if index * 8 % intervals < 8 {
                let (exact, seen, errors) = measure(&wave, &gas, stream)?;
                println!(
                    "ROW {index} {:.6} EXACT {} SEEN {} ERROR {}",
                    gas.time(),
                    row(exact),
                    row(seen),
                    row(errors)
                );
            }
        }
        let end = totals(&gas);
        println!(
            "BUDGET mass {:.2e} momentum {:.2e}",
            (end[0] / start[0] - 1.).abs(),
            (end[1] - start[1]).abs() / start[0]
        );
        println!(
            "END changes {changes} volume {:.2e} solver {:.2e} pressure {least:.6} seconds {:.1}",
            worst[0],
            worst[1],
            clock.elapsed().as_secs_f64()
        );
        Ok(())
    })?
}

fn main() -> Result<()> {
    run(&std::env::args().skip(1).collect::<Vec<_>>())
}
