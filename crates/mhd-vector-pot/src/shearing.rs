//! Local MHD on a shearing Voronoi lattice, with periodic y and
//! either periodic z or reflecting vertical-field walls.
//!
//! This is an opt-in solver. It carries the three-dimensional residual vector
//! potential with a shear-advective gauge and a separate, winding mean field.
//! Setting nz = 1 gives the 2.5D sheet. See benchmarks/discs/magnetic-shear.

mod balanced;
mod checkpoint;
mod dust;
mod dyadic;
mod floor;
mod gravity;
mod heat;
mod mesh;
mod stage_work;
mod store;
pub mod stress;
mod transport;
use crate::gauge::Cleaning;
use crate::moving3::{CellState3, OrbitalShear3};
pub use dust::{Air, Grains};
pub use dyadic::{ContactRejection, ContactRejectionReason, ContactStep};
pub use floor::Floor;
pub use gravity::{Disc, Field, Gravity};
pub use mesh::Mesh;
use mesh::{BACK, Face};
use mhd_core::{Conservative, IdealGas, Primitive, Vec3, dot, riemann, riemann_rusanov};
use moving_mesh::parallel::{self, peers};
pub use stage_work::{StageLimit, StageWork};
use std::num::NonZeroUsize;
use std::sync::atomic::{AtomicBool, Ordering};
use store::{Kept, Store, in_blocks, sums};
pub use transport::Transport;

// Odd components under z reflection. A is polar, B is axial, phi is even.
const POLAR: u16 = 0b100;
const AXIAL: u16 = 0b011;
const PRIMITIVE_ODD: u16 = 0b0110_1000; // vz, Bx, By in packed order

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Config {
    pub cells: [usize; 3],
    pub lengths: Vec3,
    pub orbit: OrbitalShear3,
    pub gamma: f64,
    /// Uniform field at t = 0, not included in the periodic curl.
    pub mean: Vec3,
    /// Constant translation of the grid and fluid for a vertical boost.
    pub vertical_speed: f64,
}

impl Config {
    fn shear(self) -> f64 {
        self.orbit.shear * self.orbit.rate
    }
    pub fn mean_at(self, time: f64) -> Vec3 {
        [
            self.mean[0],
            self.mean[1] - self.shear() * time * self.mean[0],
            self.mean[2],
        ]
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Initial {
    pub density: f64,
    pub pressure: f64,
    /// Relative to the local affine auxiliary velocity.
    pub peculiar: Vec3,
    pub potential: Vec3,
    pub phi: f64,
}

/// Integrated increments in the rotating box, including all RK weights.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Exchange {
    pub seam: Conservative,
    /// Net z impulse from the two stationary walls.
    pub wall: f64,
    pub orbit: Conservative,
    /// Integrated force and work of disc self-gravity.
    pub gravity: Conservative,
    /// Work on the imposed affine flow, already included in gravity[4].
    pub background_work: f64,
    pub shear_work: f64,
    /// Positive thermal loss to beta cooling.
    pub cooled: f64,
    /// Integrated physical dissipation. Both channels are already in the
    /// conservative energy exchange, not additional box energy sources.
    pub ohmic_heat: f64,
    pub viscous_heat: f64,
    /// What the [`Floor`] has added. The energy leaves out the energy of gravity, which
    /// then appears in [`Diagnostics::gravity_balance`].
    pub lifted: Conservative,
    /// The same energy without the flow of the orbits.
    pub lift_energy: f64,
    /// Mass that the [`Floor`] has moved to thin cells.
    pub moved: f64,
}

#[derive(Clone, Copy, Debug)]
pub struct Diagnostics {
    pub mean: Vec3,
    pub minimum_density: f64,
    pub minimum_pressure: f64,
    /// Max |div B| using the centred, row-interpolated curl stencil.
    pub centred: f64,
    /// Max |div B| from the arithmetic mean at each Voronoi face.
    pub face: f64,
    pub face_rms: f64,
    pub potential_energy: f64,
    pub gravity_balance: f64,
    pub budget: Conservative,
}

/// All data needed at step boundaries. State stores integrated lab-frame
/// mass, momentum, energy, then point values of the residual A and phi.
#[derive(Clone, Debug)]
pub struct Snapshot {
    pub config: Config,
    pub disc: Disc,
    pub transport: Transport,
    pub floor: Option<Floor>,
    pub initial_potential: f64,
    pub time: f64,
    pub state: Vec<CellState3>,
    pub initial: Conservative,
    pub exchange: Exchange,
}

impl Snapshot {
    /// A clone that a team makes together, in an array of the store.
    fn copy(&self, store: &Store) -> Self {
        let state = store.map(self.state.len(), |i| self.state[i]).into_vec();
        Self { state, ..*self }
    }
}

#[derive(Clone, Debug)]
pub struct ShearingBox {
    snapshot: Snapshot,
    mesh: Mesh,
    eos: IdealGas,
}

fn plus<const N: usize>(left: [f64; N], scale: f64, right: [f64; N]) -> [f64; N] {
    std::array::from_fn(|i| left[i] + scale * right[i])
}

/// Weights of the cubic polynomial through the values at -1, 0, 1 and 2, for a place
/// between 0 and 1.
fn cubic(x: f64) -> [f64; 4] {
    let [a, b, c] = [x + 1., x - 1., x - 2.];
    [
        -x * b * c / 6.,
        a * b * c / 2.,
        -a * x * c / 2.,
        a * x * b / 6.,
    ]
}

/// Neumaier summation. The correction stays local to a single reduction,
/// so there is no hidden state to carry across step boundaries.
#[derive(Clone, Copy, Default)]
struct Sum {
    main: f64,
    correction: f64,
}

impl Sum {
    fn add(&mut self, value: f64) {
        let next = self.main + value;
        self.correction += if self.main.abs() >= value.abs() {
            (self.main - next) + value
        } else {
            (value - next) + self.main
        };
        self.main = next;
    }

    fn total(self) -> f64 {
        self.main + self.correction
    }
}

fn totals(state: &[CellState3]) -> Conservative {
    sums(state.len(), |i| state[i].conserved)
}

/// The state and oriented ALE flux have the same transformation. The
/// kinetic cross term uses momentum *before* applying the frame offset.
pub fn boost(mut q: Conservative, jump: Vec3) -> Conservative {
    q[4] += dot([q[1], q[2], q[3]], jump) + 0.5 * q[0] * dot(jump, jump);
    for i in 0..3 {
        q[i + 1] += q[0] * jump[i];
    }
    q
}

/// All results in their order, or the first error. Only after an error does the
/// work run again to find it, so that a good stage copies nothing.
fn each<T: Copy + Send + Sync + 'static>(
    store: &Store,
    len: usize,
    spare: T,
    work: impl Fn(usize) -> Result<T, String> + Sync + Send,
) -> Result<Kept<T>, String> {
    let failed = AtomicBool::new(false);
    let out = store.map(len, |i| {
        work(i).unwrap_or_else(|_| {
            failed.store(true, Ordering::Relaxed);
            spare
        })
    });
    if failed.into_inner() {
        return parallel::try_map(len, work).map(|all| store.keep(all));
    }
    Ok(out)
}

impl Mesh {
    fn pull(&self, disc: Disc, state: &[CellState3]) -> Result<Option<Field>, String> {
        if disc.gravity == Gravity::None {
            return Ok(None);
        }
        let masses = self.store.map(state.len(), |i| state[i].conserved[0]);
        self.gravity(disc.gravity, &masses).map(Some)
    }

    fn field(&self, state: &[CellState3], mean: Vec3, i: usize) -> Vec3 {
        let [x, y, z] = self.gradient(i, POLAR, |j| state[j].potential);
        plus(mean, 1., [y[2] - z[1], z[0] - x[2], x[1] - y[0]])
    }

    fn primitive(
        &self,
        state: &[CellState3],
        mean: Vec3,
        eos: IdealGas,
        i: usize,
    ) -> Result<Primitive, String> {
        let cell = &state[i];
        if !cell.phi.is_finite() || !cell.potential.into_iter().all(f64::is_finite) {
            return Err("nonfinite shearing potential or cleaning scalar".into());
        }
        eos.recover(
            cell.conserved.map(|v| v / self.volume),
            self.field(state, mean, i),
        )
        .map_err(|why| {
            format!(
                "{why} in cell {i}, density {}",
                cell.conserved[0] / self.volume
            )
        })
    }

    fn recover(
        &self,
        state: &[CellState3],
        mean: Vec3,
        eos: IdealGas,
    ) -> Result<Kept<Primitive>, String> {
        let spare = Primitive {
            density: 0.,
            velocity: [0.; 3],
            pressure: 0.,
            magnetic: [0.; 3],
        };
        each(&self.store, state.len(), spare, |i| {
            self.primitive(state, mean, eos, i)
        })
    }

    /// The cells without a positive density and pressure, in their order.
    fn unphysical(&self, state: &[CellState3], mean: Vec3, eos: IdealGas) -> Vec<usize> {
        let failed = self.store.map(state.len(), |i| {
            self.primitive(state, mean, eos, i).is_err()
        });
        (0..state.len()).filter(|&i| failed[i]).collect()
    }

    /// The cells with less than a tenth of the density of their thinnest neighbour.
    fn holes(&self, state: &[CellState3]) -> Vec<usize> {
        let mass = |i: usize| state[i].conserved[0];
        let failed = self.store.map(state.len(), |i| {
            let mut near = self
                .contacts_of(i)
                .filter_map(|(id, _)| match self.contact(id) {
                    (a, _, other) if a == i => other,
                    (a, ..) => Some(a),
                });
            // The first neighbour ends the search for nearly every cell.
            near.all(|j| mass(i) < 0.1 * mass(j))
        });
        (0..state.len()).filter(|&i| failed[i]).collect()
    }
}

impl ShearingBox {
    fn cool(s: &mut Snapshot, mesh: &Mesh, eos: IdealGas, dt: f64) -> Result<(), String> {
        let Some(beta) = s.disc.beta else {
            return Ok(());
        };
        let fraction = -(-s.config.orbit.rate * dt / beta).exp_m1();
        let mean = s.config.mean_at(s.time);
        let q = mesh.recover(&s.state, mean, eos)?;
        // Only add one box loss to the history per half step. Adding
        // billions of small terms directly loses late-time heat.
        let gamma = s.config.gamma;
        let loss = |i: usize| fraction * mesh.volume * q[i].pressure / (gamma - 1.);
        parallel::update_indexed(&mut s.state, GRAIN, |i, cell| {
            cell.conserved[4] -= loss(i);
        });
        let [heat] = sums(q.len(), |i| [loss(i)]);
        s.exchange.cooled += heat;
        Ok(())
    }

    pub fn new(config: Config, initial: impl FnMut(Vec3) -> Initial) -> Result<Self, String> {
        Self::new_disc(config, Disc::default(), initial)
    }

    pub fn new_disc(
        config: Config,
        disc: Disc,
        initial: impl FnMut(Vec3) -> Initial,
    ) -> Result<Self, String> {
        Self::new_with_transport(config, disc, Transport::default(), initial)
    }

    /// The nonzero transport coefficients are supported on the unit-depth
    /// 2.5D sheet only. Zero coefficients use the original ideal solver.
    pub fn new_with_transport(
        config: Config,
        disc: Disc,
        transport: Transport,
        mut initial: impl FnMut(Vec3) -> Initial,
    ) -> Result<Self, String> {
        transport.validate(config)?;
        let mesh = Mesh::for_disc(config, disc, 0.)?;
        disc.validate(config)?;
        let eos = IdealGas::new(config.gamma)?;
        let n = config.cells.into_iter().product();
        let data: Vec<_> = (0..n).map(|i| initial(mesh.position(i))).collect();
        let mut state: Vec<_> = data
            .iter()
            .map(|seed| CellState3 {
                conserved: [0.; 5],
                potential: seed.potential,
                phi: seed.phi,
            })
            .collect();
        for (i, seed) in data.into_iter().enumerate() {
            let q = Primitive {
                density: seed.density,
                pressure: seed.pressure,
                velocity: plus(seed.peculiar, 1., mesh.auxiliary(mesh.position(i)[0])),
                magnetic: mesh.field(&state, config.mean, i),
            };
            state[i].conserved = eos.conservative(q)?.map(|v| v * mesh.volume);
        }
        Self::restore(Snapshot {
            config,
            disc,
            transport,
            floor: None,
            initial_potential: mesh.pull(disc, &state)?.map_or(0., |p| p.energy),
            time: 0.,
            initial: totals(&state),
            state,
            exchange: Exchange::default(),
        })
    }

    /// Switches the cooling on, off or to another time from now on, with the thermal
    /// decay time `beta` / Omega. Turbulence can then develop before the gas cools.
    pub fn set_cooling(&mut self, beta: Option<f64>) -> Result<(), String> {
        let disc = Disc {
            beta,
            ..self.snapshot.disc
        };
        disc.validate(self.snapshot.config)?;
        self.snapshot.disc = disc;
        Ok(())
    }

    /// The same gas on a grid with twice the cells along both axes, at time zero. Every
    /// cell passes its density, pressure and motion on to four, and the potential of the
    /// field is interpolated with cubic polynomials. This needs a sheet, at a time when the
    /// shear has moved the box by whole widths past its image.
    pub fn finer(&self) -> Result<Self, String> {
        let s = &self.snapshot;
        let mut config = s.config;
        let [nx, ny, nz] = config.cells;
        let gas = self.primitives()?;
        if nz != 1 || s.floor.is_some() {
            return Err("only a sheet can go to a finer grid".into());
        }
        let turns = config.shear() * s.time * config.lengths[0] / config.lengths[1];
        if (turns - turns.round()).abs() > 1e-9 {
            return Err(format!(
                "the images are {turns} widths apart, not a whole number"
            ));
        }
        config.cells = [2 * nx, 2 * ny, 1];
        config.mean = config.mean_at(s.time);
        let [dx, dy, _] = self.mesh.spacing;
        // The potential at a place, first along the columns around it and then across.
        // The shear has moved each column by its own way.
        let potential = |x: f64, y: f64| {
            let place = x / dx + 0.5 * (nx as f64 - 1.);
            let mut sum = [0.; 3];
            for (k, across) in (-1..).zip(cubic(place - place.floor())) {
                let column = (place.floor() as i64 + k).rem_euclid(nx as i64) as usize;
                let row = (y + config.shear() * s.time * self.mesh.x(column)) / dy - 0.5;
                for (k, along) in (-1..).zip(cubic(row - row.floor())) {
                    let row = (row.floor() as i64 + k).rem_euclid(ny as i64) as usize;
                    sum = plus(sum, across * along, s.state[column + nx * row].potential);
                }
            }
            sum
        };
        let mut parts = vec![0; gas.len()];
        let fine = Self::new_with_transport(config, s.disc, s.transport, |[x, y, _]| {
            // The cell of this column around `y`. The shear has moved the column.
            let column = (x / dx + 0.5 * nx as f64) as usize;
            let middle = self.mesh.x(column);
            let row = (y + config.shear() * s.time * middle) / dy;
            let i = column + nx * (row.floor().rem_euclid(ny as f64) as usize % ny);
            parts[i] += 1;
            Initial {
                density: gas[i].density,
                pressure: gas[i].pressure,
                peculiar: plus(gas[i].velocity, -1., self.mesh.auxiliary(middle)),
                potential: potential(x, y),
                phi: 0.,
            }
        })?;
        if parts.iter().any(|&n| n != 4) {
            return Err("some cells would not pass on all of their gas".into());
        }
        Ok(fine)
    }

    /// Adds a uniform field `mean` and the curl of `potential` to the present field.
    /// Density, velocity and pressure stay. The energy that comes with the field counts
    /// as if the box had begun with it, so that the budgets stay closed.
    pub fn add_field(
        &mut self,
        mean: Vec3,
        potential: impl Fn(Vec3) -> Vec3 + Sync,
    ) -> Result<(), String> {
        if self.snapshot.floor.is_some() {
            return Err("a disc with a floor takes no field".into());
        }
        let gas = self.primitives()?;
        let mut next = self.snapshot.copy(&self.mesh.store);
        // The uniform field winds up in the shear since t = 0.
        let wound = next.config.shear() * next.time * mean[0];
        next.config.mean = plus(next.config.mean, 1., plus(mean, wound, [0., 1., 0.]));
        parallel::update_indexed(&mut next.state, GRAIN, |i, cell| {
            cell.potential = plus(cell.potential, 1., potential(self.mesh.position(i)));
        });
        let now = next.config.mean_at(next.time);
        let energies = parallel::map(gas.len(), |i| {
            let [old, new] = [gas[i].magnetic, self.mesh.field(&next.state, now, i)];
            0.5 * self.mesh.volume * (dot(new, new) - dot(old, old))
        });
        let mut added = Sum::default();
        for (cell, energy) in next.state.iter_mut().zip(energies) {
            cell.conserved[4] += energy;
            added.add(energy);
        }
        next.initial[4] += added.total();
        *self = Self::restore(next)?;
        Ok(())
    }

    /// Changes the resistivity from now on. Once it has heated the gas it cannot
    /// go back to zero.
    pub fn set_resistivity(&mut self, resistivity: f64) -> Result<(), String> {
        let transport = Transport {
            resistivity,
            ..self.snapshot.transport
        };
        transport.validate(self.snapshot.config)?;
        transport.validate_heat(self.snapshot.exchange)?;
        self.snapshot.transport = transport;
        Ok(())
    }

    pub fn snapshot(&self) -> &Snapshot {
        &self.snapshot
    }
    pub fn mesh(&self) -> &Mesh {
        &self.mesh
    }

    /// Rebuild the contacts from absolute time. No cached neighbour list
    /// or previous processor ownership crosses a restart.
    fn restore(snapshot: Snapshot) -> Result<Self, String> {
        let config = snapshot.config;
        let eos = IdealGas::new(config.gamma)?;
        let mesh = Mesh::for_disc(config, snapshot.disc, snapshot.time)?;
        snapshot.disc.validate(config)?;
        snapshot.transport.validate(config)?;
        snapshot.transport.validate_heat(snapshot.exchange)?;
        let ex = snapshot.exchange;
        if snapshot.time < 0.
            || ex.cooled < 0.
            || ![
                snapshot.initial_potential,
                ex.cooled,
                ex.shear_work,
                ex.background_work,
                ex.wall,
            ]
            .into_iter()
            .all(f64::is_finite)
            || snapshot.state.len() != config.cells.into_iter().product::<usize>()
            || !snapshot
                .initial
                .iter()
                .chain(&snapshot.exchange.orbit)
                .chain(&snapshot.exchange.seam)
                .chain(&snapshot.exchange.gravity)
                .all(|x| x.is_finite())
        {
            return Err("invalid shear checkpoint".into());
        }
        mesh.recover(&snapshot.state, config.mean_at(snapshot.time), eos)?;
        let system = Self {
            snapshot,
            mesh,
            eos,
        };
        system.check_budget()?;
        Ok(system)
    }

    pub fn primitives(&self) -> Result<Vec<Primitive>, String> {
        let s = &self.snapshot;
        let gas = self
            .mesh
            .recover(&s.state, s.config.mean_at(s.time), self.eos)?;
        Ok(gas.into_vec())
    }

    fn check_budget(&self) -> Result<Conservative, String> {
        let s = &self.snapshot;
        let mut expected = plus(plus(s.initial, 1., s.exchange.seam), 1., s.exchange.orbit);
        expected = plus(expected, 1., s.exchange.gravity);
        expected = plus(expected, 1., s.exchange.lifted);
        expected[3] += s.exchange.wall;
        expected[4] -= s.exchange.cooled;
        let budget = plus(totals(&s.state), -1., expected);
        if budget.iter().enumerate().any(|(i, x)| {
            !x.is_finite()
                || x.abs()
                    > 1e-10
                        * (1.
                            + s.initial[i].abs()
                            + s.exchange.orbit[i].abs()
                            + s.exchange.gravity[i].abs()
                            + if i == 3 { s.exchange.wall.abs() } else { 0. }
                            + if i == 4 { s.exchange.cooled } else { 0. }
                            + s.exchange.lifted[i].abs()
                            + s.exchange.seam[i].abs())
        }) {
            return Err("unbalanced shearing box update".into());
        }
        Ok(budget)
    }

    pub fn diagnostics(&self) -> Result<Diagnostics, String> {
        let primitives = self.primitives()?;
        let m = &self.mesh;
        let s = &self.snapshot;
        let ex = s.exchange;
        let potential_energy = m.pull(s.disc, &s.state)?.map_or(0., |p| p.energy);
        let mut out = Diagnostics {
            potential_energy,
            gravity_balance: potential_energy - s.initial_potential + ex.gravity[4]
                - ex.background_work
                - ex.shear_work,
            face_rms: 0.,
            mean: [0.; 3],
            minimum_density: f64::INFINITY,
            minimum_pressure: f64::INFINITY,
            centred: 0.,
            face: 0.,
            budget: self.check_budget()?,
        };
        for (i, q) in primitives.iter().enumerate() {
            out.mean = plus(out.mean, 1. / primitives.len() as f64, q.magnetic);
            out.minimum_density = out.minimum_density.min(q.density);
            out.minimum_pressure = out.minimum_pressure.min(q.pressure);
            let d = m.gradient(i, AXIAL, |j| primitives[j].magnetic);
            let trace = d[0][0] + d[1][1] + d[2][2];
            let mut flux = 0.;
            for f in &m.faces {
                let hi = m.sample(i, f.way, AXIAL, |j| primitives[j].magnetic);
                let lo = m.sample(i, f.way + BACK, AXIAL, |j| primitives[j].magnetic);
                flux += 0.5 * f.area * dot(plus(hi, -1., lo), f.normal);
            }
            out.centred = out.centred.max(trace.abs());
            out.face = out.face.max(flux.abs() / m.volume);
            out.face_rms += (flux / m.volume).powi(2);
        }
        out.face_rms = (out.face_rms / primitives.len() as f64).sqrt();
        Ok(out)
    }
}

type Values = [f64; 8];

fn packed(q: Primitive, aux: Vec3) -> Values {
    let v = plus(q.velocity, -1., aux);
    [
        q.density,
        v[0],
        v[1],
        v[2],
        q.pressure,
        q.magnetic[0],
        q.magnetic[1],
        q.magnetic[2],
    ]
}

fn trace(q: Values, gradient: &[Values; 3], dx: Vec3, sign: f64) -> Primitive {
    let mut row = q;
    for k in 0..3 {
        row = plus(row, 0.5 * sign * dx[k], gradient[k]);
    }
    Primitive {
        density: row[0],
        velocity: [row[1], row[2], row[3]],
        pressure: row[4],
        magnetic: [row[5], row[6], row[7]],
    }
}

const GRAIN: NonZeroUsize = NonZeroUsize::new(256).unwrap();

struct Rate {
    cells: Kept<CellState3>,
    exchange: Exchange,
}

// Use the full graph bilaplacian on a periodic lattice. At the two
// reflecting boundaries retain the tested high-frequency residual
// (I - Sx Sy Sz) L², with binomial averages S and the parity of A.
impl Mesh {
    fn laplace(&self, i: usize, read: impl Fn(usize) -> [f64; 4]) -> [f64; 4] {
        let home = read(i);
        let mut sum = [0.; 4];
        for f in &self.faces {
            let a = self.sample(i, f.way, POLAR, &read);
            let b = self.sample(i, f.way + BACK, POLAR, &read);
            let weight = f.area * dot(f.offset, f.normal) / self.volume;
            for k in 0..4 {
                sum[k] += weight * ((a[k] - home[k]) + (b[k] - home[k]));
            }
        }
        sum
    }

    /// What damps variations of A and phi from cell to cell, and its factor. Without a
    /// field there is nothing to damp.
    fn damping(&self, state: &[CellState3], q: &[Primitive]) -> Option<(f64, Kept<[f64; 4]>)> {
        if parallel::all(state.len(), |i| {
            state[i].potential == [0.; 3] && state[i].phi == 0.
        }) {
            return None;
        }
        let h = self.spacing.into_iter().fold(f64::INFINITY, f64::min);
        let speed = |p: &Primitive| {
            ((self.config.gamma * p.pressure + dot(p.magnetic, p.magnetic)) / p.density).sqrt()
        };
        let fastest = in_blocks(q.len(), |range| {
            q[range].iter().map(speed).fold(0., f64::max)
        });
        let fastest = fastest.into_iter().fold(0., f64::max);
        let scale = 0.01 * fastest / h;
        let first = self.store.map(state.len(), |i| {
            self.laplace(i, |j| {
                let s = &state[j];
                [s.potential[0], s.potential[1], s.potential[2], s.phi]
            })
        });
        let mut second = self
            .store
            .map(state.len(), |i| self.laplace(i, |j| first[j]));
        if self.walls {
            let mut smooth = self.binomial(&second, 0);
            for axis in 1..3 {
                smooth = self.binomial(&smooth, axis);
            }
            for (value, low) in second.iter_mut().zip(smooth) {
                *value = plus(*value, -1., low);
            }
        }
        Some((scale, second))
    }
}

fn limit(q: &mut Primitive, a: Values, b: Values) {
    let clamp = |k: usize, x: f64| x.clamp(a[k].min(b[k]), a[k].max(b[k]));
    q.density = clamp(0, q.density);
    q.pressure = clamp(4, q.pressure);
    for k in 0..3 {
        q.velocity[k] = clamp(k + 1, q.velocity[k]);
        q.magnetic[k] = clamp(k + 5, q.magnetic[k]);
    }
}

// On vertical contacts separate the pressure slope supporting the
// column from the perturbation. An equilibrium pressure difference
// should not switch on a first-order diffusive mass flux.
fn pressure_slope(i: usize, plane: usize, dz: f64, q: &[Primitive], field: &Field) -> f64 {
    let source = |j: usize| q[j].density * field.acceleration[j][2];
    let residual = |lo: usize| {
        let hi = lo + plane;
        (q[hi].pressure - q[lo].pressure) / dz - 0.5 * (source(hi) + source(lo))
    };
    let slope = if i < plane {
        residual(i)
    } else if i + plane >= q.len() {
        residual(i - plane)
    } else {
        let a = residual(i - plane);
        let b = residual(i);
        if a.signum() == b.signum() {
            a.signum() * a.abs().min(b.abs())
        } else {
            0.
        }
    };
    source(i) + slope
}

/// Low-order side of the regularized blend, selected afresh for each step.
#[derive(Clone, Copy, PartialEq)]
enum AverageFlux {
    Rusanov,
    Contact,
    TraceContact,
    Balanced,
}

/// Where the first-order fluxes of the cell averages replace the reconstructed ones.
struct Blend<'a> {
    averages: AverageFlux,
    /// Every face of these cells takes the first-order flux alone. In their order.
    weak: &'a [usize],
}

impl From<AverageFlux> for Blend<'_> {
    fn from(averages: AverageFlux) -> Self {
        Self {
            averages,
            weak: &[],
        }
    }
}

struct Reconstruction<'a> {
    values: &'a [Values],
    slopes: &'a [[Values; 3]],
    regularize: bool,
    pressure: Option<Vec<balanced::Pressure>>,
}

struct FaceStates {
    left: Primitive,
    right: Primitive,
    sensor_pressure: [f64; 2],
    low_pressure: [f64; 2],
}

impl Reconstruction<'_> {
    // The stage observer must use the exact same high-order states as the
    // production face solve, including the pressure fallback on either side.
    fn pair(&self, i: usize, j: usize, dx: Vec3) -> FaceStates {
        let [a, b] = [self.values[i], self.values[j]];
        let mut left = trace(a, &self.slopes[i], dx, 1.);
        let mut right = trace(b, &self.slopes[j], dx, -1.);
        if self.regularize {
            limit(&mut left, a, b);
            limit(&mut right, a, b);
        }
        let sensor_pressure = [left.pressure, right.pressure];
        let mut low_pressure = [a[4], b[4]];
        if let Some(p) = &self.pressure
            && let Some([high, low]) = p[i].pair(&p[j], dx)
        {
            [left.pressure, right.pressure] = high;
            low_pressure = low;
        }
        FaceStates {
            left,
            right,
            sensor_pressure,
            low_pressure,
        }
    }
}

// For a step between two constant plateaux the two centred linear
// reconstructions leave half the original jump at the face. Restore
// that jump, but never turn up diffusion above the cell sensor. An
// affine profile has identical traces even on a slanted sheet face.
fn unresolved_jump(a: f64, b: f64, left: f64, right: f64) -> f64 {
    (b - a).abs().min(2. * (right - left).abs()) / (a + b)
}

impl Config {
    fn rates<'a>(
        &self,
        mesh: &Mesh,
        snapshot: &Snapshot,
        eos: IdealGas,
        dt: f64,
        blend: impl Into<Blend<'a>>,
        mut sample: Option<stage_work::StageSample<'_>>,
    ) -> Result<Rate, String> {
        let Blend { averages, weak } = blend.into();
        let time = snapshot.time;
        let disc = snapshot.disc;
        let state = &snapshot.state;
        let n = state.len();
        let store = &mesh.store;
        let q = mesh.recover(state, self.mean_at(time), eos)?;
        let x = |i| mesh.x(i);
        let gradients = |pull: Option<&Field>| {
            let values = store.map(n, |i| packed(q[i], mesh.auxiliary(x(i))));
            let slopes = store.map(n, |i| {
                let mut grad = mesh.gradient(i, PRIMITIVE_ODD, |j| values[j]);
                // The gas supports a vertical pressure gradient all the way
                // to a wall. Use the interior slope for the interior trace.
                if mesh.walls {
                    let plane = self.cells[0] * self.cells[1];
                    grad[2][4] = pressure_slope(i, plane, mesh.spacing[2], &q, pull.unwrap());
                    if i < plane || i >= n - plane {
                        let lo = if i < plane { i } else { i - plane };
                        grad[2][0] = (values[lo + plane][0] - values[lo][0]) / mesh.spacing[2];
                    }
                    // Across the surface of the disc the density falls by orders of
                    // magnitude. The centred slope of a thin cell would let it lose the
                    // density of its thick neighbour. No trace may differ from the cell
                    // by more than nine tenths, which leaves smooth flows alone.
                    if averages == AverageFlux::TraceContact {
                        for k in [0, 4] {
                            let along = |f: &Face| dot(grad.map(|d| d[k]), f.offset).abs();
                            let most = mesh.faces.iter().map(along).fold(0., f64::max);
                            let part = 0.9 * values[i][k] / most;
                            if part < 1. {
                                for slope in &mut grad {
                                    slope[k] *= part;
                                }
                            }
                        }
                    }
                }
                grad
            });
            (values, slopes)
        };
        let (pull, (values, slopes)) = if mesh.walls {
            let pull = mesh.pull(disc, state)?;
            let found = gradients(pull.as_ref());
            (pull, found)
        } else {
            // Gravity has a few steps that one thread does alone.
            let (pull, found) = parallel::join(|| mesh.pull(disc, state), || gradients(None));
            (pull?, found)
        };
        let reconstruction = Reconstruction {
            values: &values,
            slopes: &slopes,
            regularize: disc.regularize,
            pressure: if averages == AverageFlux::Balanced {
                let field = pull.as_ref().ok_or("missing radial support field")?;
                Some(balanced::Pressure::radial(mesh, field, &values, &slopes))
            } else {
                None
            },
        };
        // One Riemann problem per unoriented contact. Solve it in the
        // common face frame, where the residual velocities are periodic.
        let solve = |id: usize| -> Result<[f64; 9], String> {
            let (i, f, neighbour) = mesh.contact(id);
            let Some(j) = neighbour else {
                let mut left = trace(values[i], &slopes[i], f.offset, 1.);
                // The mirror Riemann problem has zero mass, energy and
                // tangential momentum flux. Keep the normal stress and
                // the tangential electric field, including magnetic tension.
                // Continue log density to the wall. Linear extrapolation
                // approaches zero as the inner/outer density ratio tends
                // to three, creating an arbitrarily large Alfven speed.
                let inner = mesh.adjacent(i, (f.way + BACK) % (2 * BACK));
                left.density = q[i].density * (q[i].density / q[inner].density).sqrt();
                if left.pressure <= 0. || left.density <= 0. || !left.density.is_finite() {
                    left = trace(values[i], &slopes[i], f.offset, 0.);
                }
                let mut right = left;
                right.velocity[2] *= -1.;
                right.magnetic[0] *= -1.;
                right.magnetic[1] *= -1.;
                let flux = riemann(eos, left, right, f.normal, [0.; 3])?;
                let mut row = [0.; 9];
                row[3] = flux.fluid[3];
                row[5..7].copy_from_slice(&flux.electromotive[..2]);
                row[8] = flux.max_speed;
                return Ok(row);
            };
            let FaceStates {
                left,
                right,
                sensor_pressure,
                low_pressure,
            } = reconstruction.pair(i, j, f.offset);
            let flux = riemann(eos, left, right, f.normal, [0.; 3])?;
            let mut row = [0.; 9];
            row[..5].copy_from_slice(&flux.fluid);
            row[5..8].copy_from_slice(&flux.electromotive);
            row[8] = flux.max_speed;
            if disc.regularize {
                // One weight for every conserved quantity and the EMF. Fall
                // back to cell averages at a factor of two contrast. Leave
                // smooth waves with ratios below 1.25 undiffused.
                let expected = if mesh.walls && f.shift[2] == 1 {
                    let g = &pull.as_ref().unwrap().acceleration;
                    0.5 * f.offset[2] * (q[i].density * g[i][2] + q[j].density * g[j][2])
                        / (q[i].pressure + q[j].pressure)
                } else {
                    0.
                };
                let jump = |a: f64, b: f64| ((b - a) / (a + b) - expected).abs();
                let sensor =
                    if matches!(averages, AverageFlux::TraceContact | AverageFlux::Balanced) {
                        unresolved_jump(q[i].density, q[j].density, left.density, right.density)
                            .max(unresolved_jump(
                                q[i].pressure,
                                q[j].pressure,
                                sensor_pressure[0],
                                sensor_pressure[1],
                            ))
                    } else {
                        jump(q[i].density, q[j].density).max(jump(q[i].pressure, q[j].pressure))
                    };
                let mut weight = ((9. * sensor - 1.) * 0.5).clamp(0., 1.).powi(2);
                if [i, j].iter().any(|k| weak.binary_search(k).is_ok()) {
                    weight = 1.;
                }
                if weight > 0. {
                    let average = |k: usize, pressure: f64| Primitive {
                        velocity: plus(q[k].velocity, -1., mesh.auxiliary(x(k))),
                        pressure,
                        ..q[k]
                    };
                    let solve_average = match averages {
                        AverageFlux::Rusanov => riemann_rusanov,
                        AverageFlux::Contact
                        | AverageFlux::TraceContact
                        | AverageFlux::Balanced => riemann,
                    };
                    let low = solve_average(
                        eos,
                        average(i, low_pressure[0]),
                        average(j, low_pressure[1]),
                        f.normal,
                        [0.; 3],
                    )?;
                    for (v, base) in row[..8]
                        .iter_mut()
                        .zip(low.fluid.into_iter().chain(low.electromotive))
                    {
                        *v = (1. - weight) * *v + weight * base;
                    }
                    row[8] = row[8].max(low.max_speed);
                }
            }
            Ok(row)
        };
        let faces = peers::try_own_shared(
            mesh.contact_count(),
            |range| {
                let solve = |index| solve(index + range.start);
                each(store, range.len(), [0.; 9], solve).map(Kept::into_vec)
            },
            |row, out| out.extend_from_slice(row),
            |words| words.floats(),
            String::from("a peer failed to solve a shearing face"),
        )?;
        let faces = store.keep(faces);
        let mut exchange = Exchange {
            shear_work: pull.as_ref().map_or(0., |p| p.shear_power),
            ..Exchange::default()
        };
        let cleaning = Cleaning::default();
        let radius = if self.cells[2] == 1 {
            (mesh.spacing[0] * mesh.spacing[1] / std::f64::consts::PI).sqrt()
        } else {
            (0.75 * mesh.volume / std::f64::consts::PI).cbrt()
        };
        // Forces of the orbit and of gravity, the work of gravity on the background
        // flow, and the rates without the faces.
        let orbit = |i: usize| -> Conservative {
            let [mass, mx, my, _, _] = state[i].conserved;
            let flow = mesh.auxiliary(x(i))[1];
            let twice = 2. * self.orbit.rate;
            [
                0.,
                twice * (my - mass * flow),
                -twice * mx,
                0.,
                -twice * flow * mx,
            ]
        };
        let pulled = |p: &Field, i: usize| -> Conservative {
            let mass = state[i].conserved[0];
            let flow = mesh.auxiliary(x(i))[1];
            let [fx, fy, fz] = p.acceleration[i].map(|g| mass * g);
            [0., fx, fy, fz, flow * fy + self.vertical_speed * fz]
        };
        let spare = CellState3 {
            conserved: [0.; 5],
            potential: [0.; 3],
            phi: 0.,
        };
        // The exact mass flow through the moving face multiplies
        // the potential drop. Half is assigned to each neighbour.
        let work = |p: &Field, id: usize| {
            let (i, f, neighbour) = mesh.contact(id);
            neighbour.map_or(0., |j| {
                f.area * faces[id][0] * (p.potential[i] - p.potential[j])
            })
        };
        // The fluid flux on either side of a contact.
        let received = |id: usize| -> [Conservative; 2] {
            let row = &faces[id];
            let (i, f, neighbour) = mesh.contact(id);
            let face_speed = mesh.auxiliary(x(i) + 0.5 * f.offset[0]);
            let fluid = boost(row[..5].try_into().unwrap(), face_speed);
            let seam = f.shift[0] != 0 && mesh.column(i) == self.cells[0] - 1;
            if seam && neighbour.is_some() {
                // Return the positive-x image to its original chart.
                let jump = self.shear() * self.lengths[0];
                [fluid, boost(fluid, [0., jump, 0.])]
            } else {
                [fluid; 2]
            }
        };
        let damping = if disc.regularize {
            mesh.damping(state, &q)
        } else {
            None
        };
        let cells = each(store, n, spare, |i| {
            let cell = &state[i];
            let mut force = orbit(i);
            if let Some(p) = &pull {
                force = plus(force, 1., pulled(p, i));
            }
            let grad = mesh.gradient(i, POLAR, |j| {
                let s = &state[j];
                [s.potential[0], s.potential[1], s.potential[2], s.phi]
            });
            let div = grad[0][0] + grad[1][1] + grad[2][2];
            let sound = (eos.gamma() * q[i].pressure / q[i].density).sqrt();
            // Without a divergence and a scalar there is nothing to clean. That is so
            // in a gas without field, and in a sheet whose field lies in its plane.
            let clean = div == 0. && cell.phi == 0.;
            if !clean && dt > cleaning.bounds(sound, radius)?.diffusive {
                return Err("step exceeds shearing cleaning bound".into());
            }
            // D_U A = u x B - (grad U)^T A + grad phi. The curl of
            // U x mean is accounted for by mean_at, never a periodic A.
            let mut potential = grad.map(|d| d[3]);
            potential[0] += self.shear() * cell.potential[1];
            let mut out = CellState3 {
                conserved: force,
                potential,
                phi: cleaning.rate(cell.phi, div, sound, radius)?,
            };
            if let Some((scale, high)) = &damping {
                for (p, d) in out.potential.iter_mut().zip(high[i]) {
                    *p -= scale * d;
                }
                out.phi -= scale * high[i][3];
            }
            // Every cell adds its contacts in their order, for the same rounding with any team.
            for (id, own) in mesh.contacts_of(i) {
                let (_, f, neighbour) = mesh.contact(id);
                let [fluid, received] = received(id);
                if neighbour.is_none() {
                    out.conserved[3] += -f.area * fluid[3];
                } else if own {
                    out.conserved = plus(out.conserved, -f.area, fluid);
                } else {
                    out.conserved = plus(out.conserved, f.area, received);
                }
                if let Some(p) = &pull
                    && neighbour.is_some()
                {
                    out.conserved[4] += 0.5 * work(p, id);
                }
                let emf = [faces[id][5], faces[id][6], faces[id][7]];
                out.potential = plus(out.potential, f.weight, emf);
            }
            Ok(out)
        })?;
        let signals = store.map(n, |cell| {
            mesh.contacts_of(cell).fold(0., |sum, (id, _)| {
                sum + mesh.contact(id).1.area * faces[id][8]
            })
        });
        exchange.orbit = sums(n, orbit);
        if let Some(p) = &pull {
            exchange.gravity = sums(n, |i| pulled(p, i));
            exchange.background_work = exchange.gravity[4];
            let [through] = sums(faces.len(), |id| [work(p, id)]);
            exchange.gravity[4] += through;
        }
        let count = mesh.faces.len();
        for i in (self.cells[0] - 1..n).step_by(self.cells[0]) {
            for (k, f) in mesh
                .faces
                .iter()
                .enumerate()
                .filter(|(_, f)| f.shift[0] != 0)
            {
                let [fluid, received] = received(i * count + k);
                exchange.seam = plus(exchange.seam, f.area, plus(received, -1., fluid));
            }
        }
        if mesh.walls {
            // The contacts of the top layer and the extra ones of the lowest layer.
            let plane = self.cells[0] * self.cells[1];
            for id in (n - plane) * count..faces.len() {
                let (_, f, neighbour) = mesh.contact(id);
                if neighbour.is_none() {
                    exchange.wall += -f.area * received(id)[0][3];
                }
            }
        }
        let mut rate = Rate { cells, exchange };
        // Gravity's work on the gas through the faces can fall short of the work of its
        // force on the cell, which takes heat as well. For a weak cell the neighbours pay
        // what is missing, each by its part of their heat. Only energy moves.
        if let Some(p) = &pull {
            for &i in weak {
                let v = plus(q[i].velocity, -1., mesh.auxiliary(x(i)));
                let force = p.acceleration[i].map(|g| state[i].conserved[0] * g);
                let sides = || mesh.contacts_of(i).map(|(id, _)| (id, mesh.contact(id)));
                let through = sides().fold(0., |sum, (id, _)| sum + 0.5 * work(p, id));
                let missing = dot(v, force) - through;
                let near = || sides().filter_map(|(_, (a, _, b))| if a == i { b } else { Some(a) });
                let heat = near().fold(0., |sum, j| sum + q[j].pressure);
                if missing > 0. {
                    rate.cells[i].conserved[4] += missing;
                    for j in near() {
                        rate.cells[j].conserved[4] -= missing * q[j].pressure / heat;
                    }
                }
            }
        }
        let mut available = 0.9;
        let mut viscous = Sum::default();
        let bound = if snapshot.transport != Transport::default() {
            Some(snapshot.transport.add_rates(
                mesh,
                &q,
                &slopes,
                &mut rate,
                matches!(&sample, Some(s) if s.work.is_some()).then_some(&mut viscous),
            )?)
        } else {
            None
        };
        if let Some(row) = &mut sample
            && let Some(trace) = &mut row.trace
        {
            trace.limits[row.stage] = Some(StageLimit {
                repaired: weak.len(),
                ..StageLimit::measure(mesh, &q, &signals, bound.as_ref())
            });
        }
        if let Some(bound) = bound {
            available -= dt * bound.rate;
            if !available.is_finite() {
                return Err("step exceeds shearing transport bound".into());
            }
            if available < 0. {
                return Err(ContactRejectionReason::Transport.reject(sample));
            }
        }
        if !parallel::all(n, |i| dt * signals[i] <= available * mesh.volume) {
            return Err(ContactRejectionReason::Face.reject(sample));
        }
        if let Some(stage_work::StageSample {
            work: Some(work), ..
        }) = sample
        {
            work.viscous = viscous.total() / (self.lengths[0] * self.lengths[1]);
            work.measure(mesh, snapshot, &reconstruction, &faces, &rate)?;
        }
        if let Some(pull) = pull {
            pull.done(store);
        }
        Ok(rate)
    }
}

/// How often a step may name more cells for first-order fluxes.
const REPAIRS: usize = 32;

fn average<const N: usize>(
    a: [f64; N],
    b: [f64; N],
    slope: [f64; N],
    dt: f64,
    weight: f64,
) -> [f64; N] {
    // Difference form preserves a constant, including for weight 2/3.
    plus(a, weight, plus(plus(b, -1., a), dt, slope))
}

impl ShearingBox {
    /// SSPRK(3,3) with contacts evaluated at t, t+dt and t+dt/2.
    /// No state or bookkeeping is published if a stage is rejected.
    pub fn step(&mut self, dt: f64) -> Result<(), String> {
        self.advance(dt, AverageFlux::Rusanov, None, None)
    }

    /// One experimental regularized sheet step. Use the zero-field contact
    /// limit of the reconstructed-state solver (including its HLL fallback)
    /// also for cell averages. Requires zero vertical boost, mean field, A and
    /// phi. The selection is not stored in the box or its checkpoint.
    pub fn step_contact(&mut self, dt: f64) -> Result<(), String> {
        self.advance(dt, AverageFlux::Contact, None, None)
    }

    /// Gas that moves fast through a cold cell can leave it without heat, however short
    /// the step is, and the edge of a dense arm can empty a cell. Such a step is done again
    /// with first-order fluxes through all faces of that cell, as Lemaster & Stone (2009,
    /// ApJ 691, 1092) do for a cell that would lose all its mass. Both sides of a face
    /// still see the same flux, and a step without such a cell stays the same bit by bit.
    fn advance(
        &mut self,
        dt: f64,
        averages: AverageFlux,
        mut work: Option<&mut [StageWork; 3]>,
        mut trace: Option<&mut stage_work::StageTrace>,
    ) -> Result<(), String> {
        let mut weak = Vec::new();
        for _ in 0..REPAIRS {
            let mut lost = Vec::new();
            let (work, trace) = (work.as_deref_mut(), trace.as_deref_mut());
            let done = self.attempt(dt, averages, &weak, &mut lost, work, trace);
            let known = weak.len();
            weak.append(&mut lost);
            weak.sort_unstable();
            weak.dedup();
            // First-order fluxes do not help against any other error.
            if done.is_ok() || weak.len() == known {
                return done;
            }
        }
        self.attempt(dt, averages, &weak, &mut Vec::new(), work, trace)
    }

    /// One step with first-order fluxes around the `weak` cells. If it fails because it
    /// takes the density or heat of some cells, `lost` lists them. It also fails if it
    /// leaves a hole in the gas at any other cell.
    fn attempt(
        &mut self,
        dt: f64,
        averages: AverageFlux,
        weak: &[usize],
        lost: &mut Vec<usize>,
        mut work: Option<&mut [StageWork; 3]>,
        mut trace: Option<&mut stage_work::StageTrace>,
    ) -> Result<(), String> {
        let s = &self.snapshot;
        let c = s.config;
        let supported = match s.disc.gravity {
            Gravity::Sheet(_) => true,
            Gravity::Stratified { .. } => averages == AverageFlux::TraceContact,
            _ => false,
        };
        if averages != AverageFlux::Rusanov
            && (!s.disc.regularize || !supported || c.vertical_speed != 0.)
        {
            return Err(
                "contact blend requires a regularized gravity sheet with zero vertical boost"
                    .into(),
            );
        }
        // Only the trace sensor in a sheet has been tested with a field, and the
        // power accounting leaves the magnetic terms out.
        let nonmagnetic = averages != AverageFlux::Rusanov
            && (averages != AverageFlux::TraceContact || work.is_some() || c.cells[2] > 1);
        if nonmagnetic
            && (c.mean != [0.; 3]
                || !parallel::all(s.state.len(), |i| {
                    s.state[i].potential == [0.; 3] && s.state[i].phi == 0.
                }))
        {
            return Err("this contact blend requires a nonmagnetic sheet".into());
        }
        let end = s.time + dt;
        if !dt.is_finite()
            || dt <= 0.
            || end <= s.time
            || dt * c.orbit.rate > 0.25
            || dt * c.shear().abs() * self.mesh.spacing[0] > 0.5 * self.mesh.spacing[1]
        {
            return Err("invalid shearing time step".into());
        }
        // Symmetric exact thermal substeps surround the coupled SSPRK update.
        // Keep both in private storage until every stage passes.
        let mut cooled = None;
        if s.disc.beta.is_some() {
            let cooled = cooled.insert(s.copy(&self.mesh.store));
            Self::cool(cooled, &self.mesh, self.eos, 0.5 * dt)?;
        }
        let s = cooled.as_ref().unwrap_or(s);
        let mut trial = s.copy(&self.mesh.store);
        let mut mesh = self.mesh.clone();
        // The other blends keep their recorded behaviour.
        let mut find = |mesh: &Mesh, s: &Snapshot| {
            if averages == AverageFlux::TraceContact {
                *lost = mesh.unphysical(&s.state, c.mean_at(s.time), self.eos);
            }
        };
        let stages = [(1., end), (0.25, s.time + 0.5 * dt), (2. / 3., end)];
        for (stage, (weight, time)) in stages.into_iter().enumerate() {
            let sample = (work.is_some() || trace.is_some()).then(|| stage_work::StageSample {
                work: work.as_deref_mut().map(|records| &mut records[stage]),
                stage,
                trace: trace.as_deref_mut(),
            });
            let rate = c
                .rates(
                    &mesh,
                    &trial,
                    self.eos,
                    dt,
                    Blend { averages, weak },
                    sample,
                )
                .inspect_err(|_| find(&mesh, &trial))?;
            parallel::update_indexed(&mut trial.state, GRAIN, |i, b| {
                let (a, d) = (&s.state[i], &rate.cells[i]);
                b.conserved = average(a.conserved, b.conserved, d.conserved, dt, weight);
                b.potential = average(a.potential, b.potential, d.potential, dt, weight);
                b.phi = average([a.phi], [b.phi], [d.phi], dt, weight)[0];
            });
            trial.exchange.seam = average(
                s.exchange.seam,
                trial.exchange.seam,
                rate.exchange.seam,
                dt,
                weight,
            );
            trial.exchange.orbit = average(
                s.exchange.orbit,
                trial.exchange.orbit,
                rate.exchange.orbit,
                dt,
                weight,
            );
            trial.exchange.gravity = average(
                s.exchange.gravity,
                trial.exchange.gravity,
                rate.exchange.gravity,
                dt,
                weight,
            );
            trial.exchange.lifted = average(
                s.exchange.lifted,
                trial.exchange.lifted,
                [0.; 5],
                dt,
                weight,
            );
            let work = |e: Exchange| {
                [
                    e.background_work,
                    e.shear_work,
                    e.wall,
                    e.ohmic_heat,
                    e.viscous_heat,
                    e.lift_energy,
                    e.moved,
                ]
            };
            [
                trial.exchange.background_work,
                trial.exchange.shear_work,
                trial.exchange.wall,
                trial.exchange.ohmic_heat,
                trial.exchange.viscous_heat,
                trial.exchange.lift_energy,
                trial.exchange.moved,
            ] = average(
                work(s.exchange),
                work(trial.exchange),
                work(rate.exchange),
                dt,
                weight,
            );
            trial.time = time;
            mesh = mesh.at(time)?;
            trial.lift(&mesh);
        }
        Self::cool(&mut trial, &mesh, self.eos, 0.5 * dt).inspect_err(|_| find(&mesh, &trial))?;
        let next = Self {
            snapshot: trial,
            mesh,
            eos: self.eos,
        };
        next.snapshot
            .transport
            .validate_heat(next.snapshot.exchange)?;
        let s = &next.snapshot;
        next.mesh
            .recover(&s.state, c.mean_at(s.time), next.eos)
            .inspect_err(|_| find(&next.mesh, s))?;
        if averages == AverageFlux::TraceContact {
            let mut holes = next.mesh.holes(&s.state);
            holes.retain(|i| weak.binary_search(i).is_err());
            if let Some(i) = holes.first() {
                let why = format!("step takes nearly all gas from cell {i}");
                *lost = holes;
                return Err(why);
            }
        }
        next.check_budget()?;
        let old = std::mem::replace(self, next);
        for snapshot in cooled.into_iter().chain([old.snapshot]) {
            self.mesh.store.keep(snapshot.state);
        }
        Ok(())
    }
}

#[cfg(test)]
mod contact_tests;
#[cfg(test)]
mod geometry_tests;
