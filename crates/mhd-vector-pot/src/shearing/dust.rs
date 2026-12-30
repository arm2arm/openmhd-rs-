//! Grains that are too light to move the gas. They are a fluid without pressure that drag
//! ties to the gas, as in Riols et al. (2020), and they go along with the box after each
//! step. The box does not know them.
use super::{BACK, GRAIN, Kept, Mesh, ShearingBox, Vec3, dot, parallel, plus};

/// Density of the grains, the velocity with which they pass the faces, and what they carry:
/// their velocity and that of the gas around them, both from the start of the step.
/// Velocities are relative to the orbits.
type Row = [f64; 10];
/// Mass, and mass times the velocities that go with it.
type Cell = [f64; 7];
/// The velocities along z change sign at a wall.
const ODD: u16 = 0b10_0100_1000;
/// Cells with less mass than this have grains that follow the gas.
const EMPTY: f64 = 1e-200;

/// What grains feel of the gas at one time.
pub struct Air {
    mesh: Mesh,
    /// Density times the speed of sound, and the velocity relative to the orbits.
    gas: Vec<[f64; 4]>,
    pull: Vec<Vec3>,
}

impl ShearingBox {
    pub fn air(&self) -> Result<Air, String> {
        let gas = self.primitives()?;
        let s = &self.snapshot;
        let n = gas.len();
        let pull = self.mesh.pull(s.disc, &s.state)?;
        Ok(Air {
            mesh: self.mesh.clone(),
            gas: parallel::map_indexed(n, GRAIN, |i| {
                let q = &gas[i];
                let sound = (s.config.gamma * q.pressure / q.density).sqrt();
                let v = plus(q.velocity, -1., self.mesh.auxiliary(self.mesh.x(i)));
                [q.density * sound, v[0], v[1], v[2]]
            }),
            pull: pull.map_or_else(|| vec![[0.; 3]; n], |field| field.acceleration),
        })
    }
}

/// One size of grains.
#[derive(Clone, Debug, PartialEq)]
pub struct Grains {
    /// The stopping time in a gas with density and speed of sound 1. It falls with both.
    load: f64,
    /// Mass and momentum relative to the orbits in each cell.
    cells: Vec<[f64; 4]>,
}

/// The gas between two times, moved in straight lines.
struct Between<'a> {
    ends: [&'a Air; 2],
    part: f64,
}

impl Between<'_> {
    fn mix<const N: usize>(&self, get: impl Fn(&Air) -> [f64; N]) -> [f64; N] {
        let [a, b] = self.ends.map(get);
        std::array::from_fn(|k| a[k] + self.part * (b[k] - a[k]))
    }

    fn flow(&self, i: usize) -> Vec3 {
        let [_, x, y, z] = self.mix(|air| air.gas[i]);
        [x, y, z]
    }

    fn mesh(&self) -> Result<Mesh, String> {
        let [a, b] = self.ends.map(|air| air.mesh.time);
        self.ends[0].mesh.at(a + self.part * (b - a))
    }
}

/// Velocity after the time `dt` under a steady acceleration, while drag pulls the grains
/// to a gas whose velocity goes from `then` to `now` in a straight line. This is exact, so
/// the stopping time can be much shorter than the step.
fn relax(dt: f64, stop: f64, grains: Vec3, then: Vec3, now: Vec3, force: Vec3) -> Vec3 {
    let left = (-dt / stop).exp();
    let drift = -stop * (-dt / stop).exp_m1();
    std::array::from_fn(|k| {
        now[k] + drift * (force[k] - (now[k] - then[k]) / dt) + left * (grains[k] - then[k])
    })
}

/// What passes a face, and the mass that leaves the left cell. Without pressure the grains
/// of both sides pass each other.
fn flux(left: Row, right: Row, normal: Vec3) -> (Cell, f64) {
    let speed = |q: &Row| dot([q[1], q[2], q[3]], normal);
    let out = left[0] * speed(&left).max(0.);
    let back = right[0] * speed(&right).min(0.);
    let through = std::array::from_fn(|k| match k {
        0 => out + back,
        _ => out * left[k + 3] + back * right[k + 3],
    });
    (through, out)
}

/// Change over a part of the way to a neighbour.
fn along(slope: &[Row; 3], [x, y, z]: Vec3, part: f64) -> Row {
    let [x, y, z] = [part * x, part * y, part * z];
    let [a, b, c] = slope;
    std::array::from_fn(|k| x * a[k] + y * b[k] + z * c[k])
}

impl Mesh {
    /// Slopes that keep thin cells sound. The density at a face is at least a tenth of the
    /// mean. What the grains carry differs from the mean by no more than that of the
    /// neighbours does to both sides, so that a loss does not leave a new extreme behind.
    fn slopes(&self, rows: &[Row], i: usize) -> [Row; 3] {
        let mean = rows[i];
        let (mut sides, mut low, mut high) = ([mean; 2 * BACK], mean, mean);
        for f in &self.faces {
            for way in [f.way, f.way + BACK] {
                let next = self.sample(i, way, ODD, |j| rows[j]);
                low = std::array::from_fn(|k| low[k].min(next[k]));
                high = std::array::from_fn(|k| high[k].max(next[k]));
                sides[way] = next;
            }
        }
        let slope = self.slope(|way| sides[way]);
        let mut most = [0f64; 10];
        for f in &self.faces {
            let half = along(&slope, f.offset, 0.5);
            most = std::array::from_fn(|k| most[k].max(half[k].abs()));
        }
        let part: Row = std::array::from_fn(|k| {
            let room = match k {
                0 => 0.9 * mean[k],
                1..4 => return 1.,
                _ => (high[k] - mean[k]).min(mean[k] - low[k]),
            };
            if room < most[k] { room / most[k] } else { 1. }
        });
        slope.map(|d| std::array::from_fn(|k| d[k] * part[k]))
    }

    /// Rates of the mass and of what it carries in each cell, and the mass that leaves the
    /// cell per unit of time.
    fn carry(&self, rows: &[Row]) -> Kept<(Cell, f64)> {
        let slopes = self.store.map(rows.len(), |i| self.slopes(rows, i));
        let trace =
            |i: usize, offset: Vec3, sign: f64| plus(rows[i], sign, along(&slopes[i], offset, 0.5));
        let faces = self.store.map(self.contact_count(), |id| {
            let (i, f, neighbour) = self.contact(id);
            let mut left = trace(i, f.offset, 1.);
            let right = if let Some(j) = neighbour {
                let (a, b) = (rows[i], rows[j]);
                let clamp = |q: Row| -> Row {
                    std::array::from_fn(|k| q[k].clamp(a[k].min(b[k]), a[k].max(b[k])))
                };
                left = clamp(left);
                clamp(trace(j, f.offset, -1.))
            } else {
                std::array::from_fn(|k| {
                    if ODD & (1 << k) == 0 {
                        left[k]
                    } else {
                        -left[k]
                    }
                })
            };
            let (through, out) = flux(left, right, f.normal);
            (through.map(|v| f.area * v), f.area * out)
        });
        self.store.map(rows.len(), |i| {
            let (mut sum, mut lost) = ([0.; 7], 0.);
            for (id, own) in self.contacts_of(i) {
                let (through, out) = faces[id];
                sum = plus(sum, if own { -1. } else { 1. }, through);
                lost += out - if own { 0. } else { through[0] };
            }
            (sum, lost)
        })
    }
}

impl Grains {
    /// Grains with the density `density` that move along the orbits. Their stopping time is
    /// `load` in a gas with density and speed of sound 1.
    pub fn new(
        mesh: &Mesh,
        load: f64,
        density: impl Fn(Vec3) -> f64 + Sync + Send,
    ) -> Result<Self, String> {
        let n = mesh.config.cells.into_iter().product();
        let cells = parallel::map_indexed(n, GRAIN, |i| {
            [mesh.volume * density(mesh.position(i)), 0., 0., 0.]
        });
        Self::from_cells(load, cells)
    }

    /// As they were, from [`Self::load`] and [`Self::cells`].
    pub fn from_cells(load: f64, cells: Vec<[f64; 4]>) -> Result<Self, String> {
        let good = |c: &[f64; 4]| c[0] >= 0. && c.iter().all(|x| x.is_finite());
        if !(load > 0. && load.is_finite() && cells.iter().all(good)) {
            return Err("grains need a stopping time and masses that are not negative".into());
        }
        Ok(Self { load, cells })
    }

    pub fn load(&self) -> f64 {
        self.load
    }

    /// Mass and momentum relative to the orbits in each cell of the box.
    pub fn cells(&self) -> &[[f64; 4]] {
        &self.cells
    }

    /// Takes the grains from one state of the box to a later one, in one or more steps.
    /// Returns their number.
    pub fn advance(&mut self, before: &Air, after: &Air) -> Result<u32, String> {
        let same = before.gas.len() == self.cells.len() && after.gas.len() == self.cells.len();
        if !same || after.mesh.time <= before.mesh.time {
            return Err("grains need the gas of their own box at two times".into());
        }
        let mut parts = 1;
        while parts <= 1024 {
            let mut next = Some(self.cells.clone());
            for k in 0..parts {
                let at = |x: f64| Between {
                    ends: [before, after],
                    part: (f64::from(k) + x) / f64::from(parts),
                };
                if let Some(cells) = next {
                    next = self.part(&at(0.), &at(1.), &cells)?;
                }
            }
            if let Some(cells) = next {
                self.cells = cells;
                return Ok(parts);
            }
            parts *= 2;
        }
        Err("grains move too fast for the step".into())
    }

    /// One step with Heun's rule, or nothing if it is too long.
    fn part(
        &self,
        first: &Between<'_>,
        last: &Between<'_>,
        cells: &[[f64; 4]],
    ) -> Result<Option<Vec<[f64; 4]>>, String> {
        let n = cells.len();
        let (mesh, end) = (first.mesh()?, last.mesh()?);
        let (dt, store) = (end.time - mesh.time, &mesh.store);
        let middle = Between {
            part: 0.5 * (first.part + last.part),
            ..*first
        };
        // Grains that go outwards come to slower orbits.
        let turn = 2. * mesh.config.orbit.rate;
        let back = turn - mesh.config.shear();
        // The velocity at the end of grains that have come from elsewhere with the velocity
        // `grains`, where the gas had the velocity `gas`. On the way it is about `u`.
        let pulled = |i: usize, [grains, gas]: [Vec3; 2], u: Vec3| {
            let g = middle.mix(|air| air.pull[i]);
            let force = [g[0] + turn * u[1], g[1] - back * u[0], g[2]];
            let [thick] = middle.mix(|air| [air.gas[i][0]]);
            relax(dt, self.load / thick, grains, gas, last.flow(i), force)
        };
        let carried = |i: usize, c: &Cell| -> [Vec3; 2] {
            if c[0] > EMPTY {
                [[c[1], c[2], c[3]], [c[4], c[5], c[6]]].map(|p| p.map(|p| p / c[0]))
            } else {
                [first.flow(i); 2]
            }
        };
        // The cells after one more step of the mass at the speed `u`. Each keeps at least
        // half of its own grains. With the slopes this bounds all that they carry, however
        // little is left in a cell.
        let flow = |mesh: &Mesh, cells: &[Cell], speed: Option<&[Vec3]>| {
            let rows = store.map(n, |i| {
                let [a, b] = carried(i, &cells[i]);
                let u = speed.map_or(a, |all| all[i]);
                let density = cells[i][0] / mesh.volume;
                [
                    density, u[0], u[1], u[2], a[0], a[1], a[2], b[0], b[1], b[2],
                ]
            });
            let rates = mesh.carry(&rows);
            parallel::all(n, |i| 2. * dt * rates[i].1 <= cells[i][0])
                .then(|| store.map(n, |i| plus(cells[i], dt, rates[i].0)))
        };
        let start = store.map(n, |i| {
            let ([m, x, y, z], v) = (cells[i], first.flow(i).map(|v| cells[i][0] * v));
            [m, x, y, z, v[0], v[1], v[2]]
        });
        let Some(once) = flow(&mesh, &start, None) else {
            return Ok(None);
        };
        let ahead = store.map(n, |i| {
            let from = carried(i, &once[i]);
            pulled(i, from, from[0])
        });
        let Some(twice) = flow(&end, &once, Some(&ahead[..])) else {
            return Ok(None);
        };
        let cells = store.map(n, |i| {
            let cell: Cell = std::array::from_fn(|k| 0.5 * (start[i][k] + twice[i][k]));
            let from = carried(i, &cell);
            let u = std::array::from_fn(|k| 0.5 * (from[0][k] + ahead[i][k]));
            let [x, y, z] = pulled(i, from, u).map(|v| cell[0] * v);
            [cell[0], x, y, z]
        });
        let good = parallel::all(n, |i| cells[i].iter().all(|x| x.is_finite()));
        Ok(good.then(|| cells.into_vec()))
    }
}

#[cfg(test)]
mod tests {
    use super::{Air, Grains};
    use crate::moving3::OrbitalShear3;
    use crate::shearing::{Config, Disc, Gravity, Initial, Mesh, ShearingBox, Vec3};
    use moving_mesh::parallel;
    use std::f64::consts::TAU;

    fn config(cells: [usize; 3], lengths: Vec3) -> Config {
        Config {
            cells,
            lengths,
            orbit: OrbitalShear3 {
                rate: 1.,
                shear: 1.5,
            },
            gamma: 5. / 3.,
            mean: [0.; 3],
            vertical_speed: 0.,
        }
    }

    /// Gas at rest on its orbits with density times speed of sound 1.
    fn still(c: Config, layers: bool, time: f64) -> Air {
        let disc = Disc {
            gravity: Gravity::Stratified { g: 0., nu: 1. },
            beta: None,
            regularize: true,
        };
        let mesh = if layers {
            Mesh::for_disc(c, disc, time).unwrap()
        } else {
            c.mesh(time).unwrap()
        };
        let n = c.cells.into_iter().product();
        let height = |i: usize| mesh.position(i)[2] - 0.5 * c.lengths[2];
        let pull = (0..n).map(|i| [0., 0., if layers { -height(i) } else { 0. }]);
        Air {
            gas: vec![[1., 0., 0., 0.]; n],
            pull: pull.collect(),
            mesh,
        }
    }

    fn run(c: Config, layers: bool, grains: &mut Grains, end: f64, steps: u32) -> Mesh {
        let time = |k: u32| end * f64::from(k) / f64::from(steps);
        let mut before = still(c, layers, 0.);
        for k in 1..=steps {
            let after = still(c, layers, time(k));
            assert_eq!(grains.advance(&before, &after), Ok(1));
            before = after;
        }
        before.mesh
    }

    /// Free grains all swing around their orbits together, and carry a wave of density with
    /// them while the shear winds it up.
    #[test]
    fn free_grains_follow_their_epicycles() {
        let speed = 0.3;
        let k = TAU / 2.;
        let wave = |x: f64, y: f64| 1. + 0.3 * (k * (x + y)).sin();
        let errors = [32, 64].map(|n: u32| {
            let cells = n as usize;
            let c = config([cells, cells, 1], [2., 2., 1.]);
            let mesh = c.mesh(0.).unwrap();
            let mut grains = Grains::new(&mesh, 1e12, |[x, y, _]| wave(x, y)).unwrap();
            for cell in &mut grains.cells {
                cell[1] = speed * cell[0];
            }
            let total = |g: &Grains| g.cells.iter().map(|c| c[0]).sum::<f64>();
            let first = total(&grains);
            let mesh = run(c, false, &mut grains, 1., 4 * n);
            assert!((total(&grains) / first - 1.).abs() < 1e-13);
            let (sin, cos) = 1f64.sin_cos();
            let mut worst = [0f64; 2];
            for (i, cell) in grains.cells.iter().enumerate() {
                let [x, y, _] = mesh.position(i);
                let (x, y) = (x - speed * sin, y - 2. * speed * (cos - 1.));
                let error = cell[0] / mesh.volume - wave(x, y + 1.5 * x);
                let u = [cell[1] / cell[0], cell[2] / cell[0]];
                let slip = (u[0] - speed * cos).hypot(u[1] + 0.5 * speed * sin);
                worst = [worst[0] + error.abs(), worst[1].max(slip)];
            }
            [worst[0] / f64::from(n * n), worst[1]]
        });
        println!("{errors:?}");
        for (k, most) in [(0, 0.002), (1, 0.0001)] {
            assert!(errors[1][k] < most && errors[1][k] < 0.35 * errors[0][k]);
        }
    }

    /// Drag damps the same motion, in steps shorter and longer than the stopping time.
    #[test]
    fn drag_stops_grains() {
        for (stop, steps) in [(0.5, 8), (0.02, 8)] {
            let errors = [1, 2].map(|finer| {
                let c = config([8, 8, 1], [1., 1., 1.]);
                let mut grains = Grains::new(&c.mesh(0.).unwrap(), stop, |_| 2.).unwrap();
                for cell in &mut grains.cells {
                    cell[1] = 0.1 * cell[0];
                }
                run(c, false, &mut grains, 0.5, finer * steps);
                let left = 0.1 * (-0.5 / stop).exp();
                let (sin, cos) = 0.5f64.sin_cos();
                let slip =
                    |c: &[f64; 4]| (c[1] / c[0] - left * cos).hypot(c[2] / c[0] + 0.5 * left * sin);
                grains.cells.iter().map(slip).fold(0., f64::max)
            });
            println!("{errors:?}");
            assert!(errors[1] < 5e-5 && errors[1] < 0.3 * errors[0]);
        }
    }

    /// In still gas under the pull of the star a Gaussian layer stays one. Its width obeys
    /// w'' = -w - w' / stop.
    #[test]
    fn grains_settle() {
        for (stop, end) in [(0.2, 2.), (0.01, 10.)] {
            let errors = [64, 128].map(|n: u32| {
                let c = config([4, 4, n as usize], [1., 1., 6.]);
                let mesh = still(c, true, 0.).mesh;
                let layer = |z: f64, w: f64| (-0.5 * ((z - 3.) / w).powi(2)).exp() / w;
                let mut grains = Grains::new(&mesh, stop, |p| layer(p[2], 0.6)).unwrap();
                run(c, true, &mut grains, end, (end * f64::from(n)) as u32);
                let root = (0.25 / (stop * stop) - 1.).sqrt();
                let (a, b) = (root - 0.5 / stop, -root - 0.5 / stop);
                let width = 0.6 * (b * (a * end).exp() - a * (b * end).exp()) / (b - a);
                let error = |i: usize| {
                    let [_, _, z] = mesh.position(i);
                    (grains.cells[i][0] / mesh.volume - layer(z, width)).abs()
                };
                let count = grains.cells.len();
                (0..count).map(error).sum::<f64>() / count as f64
            });
            println!("{errors:?}");
            assert!(errors[1] < 0.3 * errors[0] && errors[1] < 2e-3);
        }
    }

    /// Fine dust stays with the gas of a turbulent sheet, and any team gives the same bits.
    #[test]
    fn fine_dust_follows_the_gas() {
        let apart = [32, 64].map(|n: u32| {
            let cells = n as usize;
            let disc = Disc {
                gravity: Gravity::Sheet(0.2),
                beta: Some(5.),
                regularize: true,
            };
            let c = config([cells, cells, 1], [6., 6., 1.]);
            let mut sim = ShearingBox::new_disc(c, disc, |[x, y, _]| {
                let (a, b) = (TAU * x / 6., TAU * y / 6.);
                Initial {
                    density: 1. + 0.3 * (a + b).sin(),
                    pressure: 0.6,
                    peculiar: [0.4 * b.sin(), 0.3 * (a - b).cos(), 0.],
                    potential: [0.; 3],
                    phi: 0.,
                }
            })
            .unwrap();
            let gas = |sim: &ShearingBox| -> Vec<f64> {
                sim.snapshot()
                    .state
                    .iter()
                    .map(|c| c.conserved[0])
                    .collect()
            };
            let (first, volume) = (gas(&sim), sim.mesh().volume());
            let cells = (0..first.len()).map(|i| {
                let q = &sim.snapshot().state[i].conserved;
                let flow = sim.mesh().auxiliary(sim.mesh().position(i)[0]);
                [q[0], q[1], q[2] - q[0] * flow[1], q[3]]
            });
            let start = Grains::from_cells(1e-4, cells.collect()).unwrap();
            let mut air = vec![sim.air().unwrap()];
            for _ in 0..n {
                sim.step_trace_contact_with_limits(0.5 / f64::from(n), &mut [None; 3])
                    .unwrap();
                air.push(sim.air().unwrap());
            }
            let follow = |threads: usize| {
                parallel::with_threads(threads, || {
                    let mut grains = start.clone();
                    for pair in air.windows(2) {
                        grains.advance(&pair[0], &pair[1]).unwrap();
                    }
                    grains
                })
                .unwrap()
            };
            let grains = follow(1);
            assert_eq!(grains, follow(3));
            let last = gas(&sim);
            let mean = |f: &dyn Fn(usize) -> f64| {
                (0..last.len()).map(f).sum::<f64>() / last.len() as f64 / volume
            };
            let change = mean(&|i| (last[i] - first[i]).abs());
            let error = mean(&|i| (grains.cells[i][0] - last[i]).abs());
            println!("moved {change}, apart {error}");
            assert!(change > 0.05);
            error
        });
        assert!(apart[1] < 0.35 * apart[0] && apart[1] < 0.003);
    }

    /// Cells that are left nearly empty behind the grains do not make them faster. The gas
    /// is too thin to matter, and there is no force along z.
    #[test]
    fn thin_cells_keep_their_speed() {
        let c = config([8, 8, 64], [2., 2., 4.]);
        let mesh = still(c, true, 0.).mesh;
        let peak = |z: f64| (-60. * (z - 2.).powi(2)).exp();
        let mut grains = Grains::new(&mesh, 1e12, |p| peak(p[2])).unwrap();
        let drift = |z: f64| 0.8 * (3. * z).sin() + 0.2 * (31. * z).cos();
        for (i, cell) in grains.cells.iter_mut().enumerate() {
            cell[3] = cell[0] * drift(mesh.position(i)[2]);
        }
        let total = |g: &Grains| g.cells.iter().map(|c| c[0]).sum::<f64>();
        let first = total(&grains);
        let air = |time: f64| {
            let mut air = still(c, true, time);
            air.pull.fill([0.; 3]);
            air
        };
        let mut before = air(0.);
        for k in 1..=400 {
            let after = air(0.01 * f64::from(k));
            assert!(grains.advance(&before, &after).unwrap() <= 4);
            before = after;
            for cell in grains.cells.iter().filter(|c| c[0] > super::EMPTY) {
                assert!(cell[3].abs() <= 1.0001 * cell[0]);
            }
        }
        assert!((total(&grains) / first - 1.).abs() < 1e-12);
    }
}
