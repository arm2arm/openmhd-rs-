//! Dyadic local predictor/corrector clocks for the isolated disk.
//! All pair and face exchanges use the finest quadrature in a window.
//! Only owners whose blocks have closed may restart from the integrated state.
use super::*;
use galaxy_sim::{
    gas::{Primitive, conserved},
    voronoi::WALL,
};
use mhd_parallel::{partition::EntityId, time_bins::dyadic_work};

pub(super) const WINDOWS: usize = 4;
const WIDTH: f64 = CADENCE / WINDOWS as f64;
const DEPTH: u8 = 6;

pub(super) struct Plan {
    pub ticks: usize,
    pub dt: f64,
    pub stride: Vec<usize>,
    shortest_bound: f64,
}

impl Plan {
    fn new(width: f64, bins: &[u8], shortest_bound: f64) -> Self {
        let ticks = 1_usize << bins.iter().copied().max().unwrap();
        Self {
            ticks,
            dt: width / ticks as f64,
            stride: bins.iter().map(|b| ticks >> b).collect(),
            shortest_bound,
        }
    }
    pub fn report(&self, window: usize, previous: &mut Vec<usize>) {
        let mut counts = [0usize; DEPTH as usize + 1];
        let mut changed = 0;
        let mut updates = 0;
        for (i, &stride) in self.stride.iter().enumerate() {
            let steps = self.ticks / stride;
            counts[steps.ilog2() as usize] += 1;
            updates += steps;
            if let Some(last) = previous.get_mut(i) {
                changed += usize::from(*last != steps);
                *last = steps;
            } else {
                previous.push(steps);
            }
        }
        let hist = counts.map(|x| x.to_string()).join(",");
        println!(
            "BINS,{window},{},{updates},{changed},{},{hist}",
            self.ticks, self.shortest_bound
        );
    }
}

pub(super) fn schedule(p: &[Parcel], gas: Option<&Gas>, h: f64) -> Result<Plan> {
    let neighbors: Vec<[usize; 2]> = if let Some(gas) = gas {
        gas.mesh
            .faces
            .iter()
            .filter(|f| f.right != WALL)
            .map(|f| [f.left as usize, f.right as usize])
            .collect()
    } else {
        sph::neighbors(p, h)
    };
    let mut closing = vec![0.0_f64; p.len()];
    for &[i, j] in &neighbors {
        let d = sub(p[i].x, p[j].x);
        let speed = -dot(d, sub(p[i].v, p[j].v)) / norm(d).max(1e-30);
        closing[i] = closing[i].max(speed);
        closing[j] = closing[j].max(speed);
    }
    let owners: Vec<_> = p
        .iter()
        .enumerate()
        .map(|(i, q)| {
            // The mesh is one kpc thick. Its volume gives the planar area in code units.
            let length = gas.map_or(h / 1.5, |g| g.mesh.shapes[i].volume.sqrt());
            let sound = (GAMMA * (GAMMA - 1.) * q.u).sqrt();
            let wave = 0.16 * length / (sound + closing[i]);
            let orbit = 0.065 * (length / norm(gravity(q.x)).max(1e-30)).sqrt();
            (EntityId::new(0, i as u64), wave.min(orbit))
        })
        .collect();
    let work = dyadic_work(WIDTH, DEPTH, &owners, &neighbors)?;
    let bins: Vec<_> = work.iter().map(|w| w.bin()).collect();
    let shortest = owners.iter().map(|x| x.1).fold(f64::INFINITY, f64::min);
    Ok(Plan::new(WIDTH, &bins, shortest))
}

// The local predictor samples the entire interval, excluding registered
// exchanges until close. Only the isolated disk's zero tracers are carried.
fn interpolate(a: Primitive, b: Primitive, f: f64) -> Primitive {
    Primitive {
        density: a.density + f * (b.density - a.density),
        pressure: a.pressure + f * (b.pressure - a.pressure),
        velocity: shift(a.velocity, f, sub(b.velocity, a.velocity)),
        ..a
    }
}

pub(super) fn mesh_window(gas: &mut Gas, plan: &Plan, cap: f64) -> Result<Tracking> {
    let dt = plan.dt;
    let mut forecast: Vec<Option<(Primitive, Primitive)>> = vec![None; gas.len()];
    let mut sample = gas.cells.clone();
    let mut stats = Tracking::default();
    for tick in 0..plan.ticks {
        // Build simultaneous face data at the common gravity half tick.
        // gas.cells is the running conservative register, never a forecast.
        for (i, (&stride, q)) in plan.stride.iter().zip(&mut sample).enumerate() {
            let age = tick % stride;
            if age == 0 {
                *q = gas.cells[i];
                q.kick(scale(0.5 * dt, gravity(gas.sites[i])));
            } else {
                let (a, b) = forecast[i].expect("missing open block");
                let state = interpolate(a, b, age as f64 / stride as f64);
                if !(state.density > 0. && state.pressure > 0.) {
                    return Err(format!("invalid coarse predictor at cell {i}, tick {tick}").into());
                }
                *q = conserved(&state, gas.mesh.shapes[i].volume, gas.gamma);
            }
        }
        std::mem::swap(&mut gas.cells, &mut sample);
        let prepared = trajectory(gas, dt, cap);
        std::mem::swap(&mut gas.cells, &mut sample);
        let (prepared, mut t) = prepared?;
        // Each cell receives gravity half-kicks on its own clock. Intermediate
        // face solves see the linearly predicted primitive and physical time.
        for (i, &stride) in plan.stride.iter().enumerate() {
            if tick % stride == 0 {
                let block = dt * stride as f64;
                let accel = gravity(gas.sites[i]);
                gas.cells[i].kick(scale(0.5 * block, accel));
                if stride > 1 {
                    let mut end = gas.forecast(&prepared, i, block);
                    end.velocity = shift(end.velocity, block, accel);
                    forecast[i] = Some((prepared.states[i], end));
                }
            }
        }
        // Every division of a moving face, including a change of neighbours,
        // is integrated once for both owners, with the original volume correction.
        transport(gas, &prepared, dt, &mut t)?;
        for (i, &stride) in plan.stride.iter().enumerate() {
            if (tick + 1) % stride == 0 {
                gas.cells[i].kick(scale(0.5 * dt * stride as f64, gravity(gas.sites[i])));
                forecast[i] = None;
            }
        }
        stats.before += t.before / plan.ticks as f64;
        stats.after += t.after / plan.ticks as f64;
        stats.slip2 += t.slip2 / plan.ticks as f64;
        stats.max_slip = stats.max_slip.max(t.max_slip);
        stats.change += t.change;
    }
    assert!(forecast.iter().all(Option::is_none));
    Ok(stats)
}

#[test]
fn single_clock_reproduces_both_integrators() {
    let p = initial([32, 32]);
    let plan = Plan::new(0.125, &vec![0; p.len()], 0.125);
    let mut a = gas_from(&p).unwrap();
    let mut b = gas_from(&p).unwrap();
    mesh_step(&mut a, plan.dt, 0.2).unwrap();
    mesh_window(&mut b, &plan, 0.2).unwrap();
    assert_eq!(a.sites, b.sites);
    assert_eq!(a.cells, b.cells);
    let (mut a, mut b) = (p.clone(), p);
    let h = 1.5 * 2. * HALF / 32.;
    assert_eq!(
        sph::advance(&mut a, h, plan.dt),
        sph::window(&mut b, h, &plan)
    );
    for (x, y) in a.iter().zip(b) {
        assert_eq!((x.x, x.v, x.m, x.u), (y.x, y.v, y.m, y.u));
    }
}

#[test]
fn mixed_clocks_conserve_and_change_trajectories() {
    let p = initial([32, 32]);
    let bins: Vec<u8> = (0..p.len()).map(|i| ((i % 32) / 16) as u8).collect();
    let plan = Plan::new(WIDTH, &bins, WIDTH / 2.);
    let uniform = Plan::new(WIDTH, &vec![1; p.len()], WIDTH / 2.);
    let mut a = gas_from(&p).unwrap();
    let mut b = gas_from(&p).unwrap();
    mesh_window(&mut a, &plan, 0.2).unwrap();
    mesh_window(&mut b, &uniform, 0.2).unwrap();
    assert!((a.total().mass / MASS - 1.).abs() < 1e-12 && a.added == 0.);
    assert!(a.sites != b.sites && a.cells != b.cells);
    assert!(a.cells.iter().all(|q| q.mass > 0. && q.thermal() > 0.));
    let (mut a, mut b) = (p.clone(), p);
    let h = 1.5 * 2. * HALF / 32.;
    sph::window(&mut a, h, &plan);
    sph::window(&mut b, h, &uniform);
    assert!(a.iter().zip(&b).all(|(x, y)| x.m == y.m && x.u > 0.));
    assert!(a.iter().zip(&b).any(|(x, y)| x.x != y.x));
}
