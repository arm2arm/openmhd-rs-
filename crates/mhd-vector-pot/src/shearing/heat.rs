//! Conduction of heat in steps of its own.
//!
//! In the stages of the gas the conduction limits the step to a part of h^2, which on a
//! fine sheet is much less than sound allows. At fixed density it only spreads the
//! temperature. That takes a few cheap stages of the scheme RKL2 of Meyer, Balsara &
//! Aslam (2014), which is of second order and stable for a step that grows with the
//! square of their number.
use super::{
    GRAIN, IdealGas, Mesh, ShearingBox, Snapshot, StageLimit, in_blocks, mesh::BACK, parallel,
};
use mhd_core::dot;

/// Part of the longest stable step.
const SAFE: f64 = 0.9;

/// The heat that a cell has gained and its temperature.
#[derive(Clone, Copy)]
struct Warmth {
    gain: f64,
    temperature: f64,
}

/// The smallest odd number of stages for a step of `length` times the rate at which a
/// cell exchanges its heat. An even number damps the shortest waves less.
fn stages(length: f64) -> Option<u32> {
    let reach = |s: u32| SAFE * 0.25 * f64::from(s * s + s - 2);
    (3..1000).step_by(2).find(|&s| length <= reach(s))
}

/// The weights of stage `j` of `s`: of the last two stages, of the present flow of heat
/// and of the first one.
fn weights(j: u32, s: u32) -> [f64; 4] {
    let [j, s] = [j, s].map(f64::from);
    let b = |j: f64| {
        if j < 2. {
            1. / 3.
        } else {
            (j * j + j - 2.) / (2. * j * (j + 1.))
        }
    };
    let width = 4. / (s * s + s - 2.);
    if j == 1. {
        return [0., 0., b(1.) * width, 0.];
    }
    let last = (2. * j - 1.) / j * b(j) / b(j - 1.);
    let flow = last * width;
    let before = -(j - 1.) / j * b(j) / b(j - 2.);
    [last, before, flow, -(1. - b(j - 1.)) * flow]
}

/// Exchanges heat for the time `dt` on a mesh at rest. Only the energies change.
/// Returns the number of stages.
fn conduct(s: &mut Snapshot, mesh: &Mesh, eos: IdealGas, dt: f64) -> Result<u32, String> {
    let conductivity = s.transport.conductivity;
    if conductivity == 0. {
        return Ok(0);
    }
    let (n, store, cv) = (s.state.len(), &mesh.store, 1. / (eos.gamma() - 1.));
    let q = mesh.recover(&s.state, s.config.mean_at(s.time), eos)?;
    let ways: Vec<_> = mesh
        .faces
        .iter()
        .map(|f| {
            let through = conductivity * f.area / dot(f.normal, f.offset);
            (f.way, through)
        })
        .collect();
    let low = in_blocks(n, |range| {
        q[range]
            .iter()
            .map(|q| q.density)
            .fold(f64::INFINITY, f64::min)
    });
    let low = low.into_iter().fold(f64::INFINITY, f64::min);
    let open: f64 = ways.iter().map(|(_, through)| 2. * through).sum();
    let count = stages(dt * open / (cv * mesh.volume * low))
        .ok_or("conduction of heat needs too many stages")?;

    let start = |i: usize| q[i].pressure / q[i].density;
    let warmth = |i: usize, gain: f64| Warmth {
        gain,
        temperature: start(i) + gain / (cv * mesh.volume * q[i].density),
    };
    // Both sides of a face see the same number with the other sign.
    let flow = |i: usize, now: &[Warmth]| {
        let mine = now[i].temperature;
        let from = |way| now[mesh.adjacent(i, way)].temperature - mine;
        let through = |sum, &(way, k): &(usize, f64)| sum + k * from(way) + k * from(way + BACK);
        ways.iter().fold(0., through)
    };
    let mut before = store.map(n, |i| warmth(i, 0.));
    let first = store.map(n, |i| dt * flow(i, &before));
    let [.., begin, _] = weights(1, count);
    let mut now = store.map(n, |i| warmth(i, begin * first[i]));
    for stage in 2..=count {
        let [a, b, c, d] = weights(stage, count);
        let next = store.map(n, |i| {
            let old = a * now[i].gain + b * before[i].gain;
            warmth(i, old + c * dt * flow(i, &now) + d * first[i])
        });
        before = std::mem::replace(&mut now, next);
    }
    parallel::update_indexed(&mut s.state, GRAIN, |i, cell| {
        cell.conserved[4] += now[i].gain;
    });
    Ok(count)
}

impl ShearingBox {
    /// As [`Self::step_trace_contact_with_limits`], but heat is conducted in steps of its
    /// own, half of it before and half after the step of the gas. The conductivity then
    /// limits neither `dt` nor `limits`.
    ///
    /// The choice is not stored in the box or its checkpoint.
    pub fn step_split_heat(
        &mut self,
        dt: f64,
        limits: &mut [Option<StageLimit>; 3],
    ) -> Result<(), String> {
        *limits = [None; 3];
        if !(dt > 0. && dt.is_finite()) {
            return Err("invalid shearing time step".into());
        }
        let store = &self.mesh.store;
        let mut next = Self {
            snapshot: self.snapshot.copy(store),
            mesh: self.mesh.clone(),
            eos: self.eos,
        };
        let conductivity = self.snapshot.transport.conductivity;
        conduct(&mut next.snapshot, &next.mesh, next.eos, 0.5 * dt)?;
        next.snapshot.transport.conductivity = 0.;
        next.step_trace_contact_with_limits(dt, limits)?;
        next.snapshot.transport.conductivity = conductivity;
        conduct(&mut next.snapshot, &next.mesh, next.eos, 0.5 * dt)?;
        next.check_budget()?;
        let old = std::mem::replace(self, next);
        self.mesh.store.keep(old.snapshot.state);
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::super::{Config, Disc, Initial, OrbitalShear3, Transport};
    use super::*;

    const GAMMA: f64 = 1.6;

    fn sheet(cells: usize, conductivity: f64, gas: impl FnMut([f64; 3]) -> Initial) -> ShearingBox {
        let orbit = OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        };
        let config = Config {
            cells: [cells, cells, 1],
            lengths: [2., 2., 1.],
            orbit,
            gamma: GAMMA,
            mean: [0.; 3],
            vertical_speed: 0.,
        };
        let law = Transport {
            conductivity,
            ..Transport::default()
        };
        ShearingBox::new_with_transport(config, Disc::default(), law, gas).unwrap()
    }

    fn gas(density: f64, temperature: f64) -> Initial {
        Initial {
            density,
            pressure: density * temperature,
            peculiar: [0.1, 0.2, 0.3],
            potential: [0.; 3],
            phi: 0.,
        }
    }

    /// The box at a time with faces that have slid by part of a cell.
    fn slid(sim: ShearingBox) -> (Snapshot, Mesh) {
        (sim.snapshot.clone(), sim.mesh.at(0.137).unwrap())
    }

    fn temperatures(s: &Snapshot, mesh: &Mesh, eos: IdealGas) -> Vec<f64> {
        let q = mesh.recover(&s.state, [0.; 3], eos).unwrap();
        q.iter().map(|q| q.pressure / q.density).collect()
    }

    #[test]
    fn a_wave_of_heat_decays_to_second_order() {
        let phase = |y: f64| std::f64::consts::PI * y;
        let sim = sheet(16, 0.3, |[_, y, _]| gas(1.5, 1. + 0.1 * phase(y).cos()));
        let eos = sim.eos;
        // The wave shears with the gas, so its phase is that of the rows at t = 0. The
        // decay follows from the change of phase across each face.
        let row = sim.mesh.clone();
        let (start, mesh) = slid(sim);
        let decay: f64 = mesh
            .faces
            .iter()
            .map(|f| {
                let y = |i| row.position(i)[1];
                let turn = |way| 1. - phase(y(mesh.adjacent(100, way)) - y(100)).cos();
                0.3 * f.area / dot(f.normal, f.offset) * (turn(f.way) + turn(f.way + BACK))
            })
            .sum();
        let decay = decay * (GAMMA - 1.) / (mesh.volume * 1.5);
        let amplitude = |s: &Snapshot| {
            let t = temperatures(s, &mesh, eos);
            let wave = |i: usize| (t[i] - 1.) * phase(row.position(i)[1]).cos();
            2. * (0..t.len()).map(wave).sum::<f64>() / t.len() as f64
        };
        let end = 1. / decay;
        let error = |steps: u32| {
            let mut s = start.clone();
            for _ in 0..steps {
                // The order needs the same number of stages for all lengths of the step.
                let used = conduct(&mut s, &mesh, eos, end / f64::from(steps)).unwrap();
                assert_eq!(used, 3);
            }
            (amplitude(&s) / amplitude(&start) - (-1_f64).exp()).abs()
        };
        assert!(decay > 1.);
        let errors = [40, 80, 160].map(error);
        assert!(errors[2] < 1e-5, "{errors:?}");
        for pair in errors.windows(2) {
            let order = (pair[0] / pair[1]).log2();
            assert!((order - 2.).abs() < 0.1, "{errors:?}");
        }
    }

    #[test]
    fn conduction_spreads_heat_and_changes_nothing_else() {
        let mut dice = 7_u64;
        let mut roll = || {
            dice = dice
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            (dice >> 33) as f64 / 2_f64.powi(31)
        };
        let sim = sheet(24, 0.06, |_| gas(0.02 * 200_f64.powf(roll()), 0.1 + roll()));
        let eos = sim.eos;
        let (start, mesh) = slid(sim);
        let first = temperatures(&start, &mesh, eos);
        let range = |t: &[f64]| {
            let low = t.iter().copied().fold(f64::INFINITY, f64::min);
            (low, t.iter().copied().fold(0., f64::max))
        };
        let (low, high) = range(&first);
        let mut used = Vec::new();
        for dt in [1e-4, 1e-3, 1e-2, 1e-1] {
            let mut s = start.clone();
            used.push(conduct(&mut s, &mesh, eos, dt).unwrap());
            let mut change = 0.;
            let mut moved = 0.;
            for (new, old) in s.state.iter().zip(&start.state) {
                assert_eq!(new.conserved[..4], old.conserved[..4]);
                assert_eq!((new.potential, new.phi), (old.potential, old.phi));
                change += new.conserved[4] - old.conserved[4];
                moved += (new.conserved[4] - old.conserved[4]).abs();
            }
            assert!(change.abs() < 1e-13 * moved, "{change} of {moved}");
            let (coldest, hottest) = range(&temperatures(&s, &mesh, eos));
            assert!(coldest >= low && hottest <= high);
        }
        assert!(used.is_sorted() && used[0] == 3 && used[3] > 9, "{used:?}");
    }

    #[test]
    fn the_stages_reach_far_enough() {
        // (s^2 + s - 2) / 4 explicit steps with s stages.
        assert_eq!(
            [0.1, 2.2, 2.3, 6.2, 6.4].map(stages).map(Option::unwrap),
            [3, 3, 5, 5, 7]
        );
        assert_eq!(stages(f64::NAN), None);
        // A uniform rate must be followed exactly to second order.
        for s in [3, 5, 9] {
            let end = |z: f64| {
                let [mut before, mut now] = [0., weights(1, s)[2] * z];
                for j in 2..=s {
                    let [a, b, c, d] = weights(j, s);
                    let next = a * now + b * before + c * z * (1. + now) + d * z;
                    before = std::mem::replace(&mut now, next);
                }
                1. + now
            };
            let z = 1e-3;
            assert!((end(-z) - (1. - z + 0.5 * z * z)).abs() < z.powi(3));
            // Stable up to the limit.
            let far = -0.5 * f64::from(s * s + s - 2);
            for k in 0..=1000 {
                assert!(end(far * f64::from(k) / 1000.).abs() <= 1. + 1e-12);
            }
        }
    }
}
