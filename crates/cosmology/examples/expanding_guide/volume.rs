//! Exact plane integrals for every interaction involving gas.
//! Keep the dark-only TreePM pair energy and acceleration in three dimensions.
use super::*;
use cosmology::periodic_plane_gravity;

#[cfg(test)]
#[path = "volume/tests.rs"]
mod tests;

pub(super) struct Diagnostics {
    // Gas self energy, cross energy, dark short energy, maximum symmetry error.
    sums: [f64; 4],
    // Gas slab mass, particle x, followed by (g_x, phi) due to each species
    // on each species, in order GG, GD, DG, DD. First index is the target.
    rows: Vec<[f64; 10]>,
}

impl Diagnostics {
    pub(super) fn write(&self, out: &mut impl Write, step: usize) -> Result<()> {
        observe::line(out, "VOLUME", step, &self.sums)?;
        for (i, row) in self.rows.iter().enumerate() {
            observe::line(out, &format!("SLICE {step}"), i, row)?;
        }
        Ok(())
    }
}

fn delta(x: f64, y: f64) -> f64 {
    (x - y) - (x - y).round()
}

// The starting dark lattice is offset by half a cell in y and z. A fluid
// cell can share the slab mean only while that transverse symmetry holds.
fn geometry(state: &State) -> Result<(Vec<f64>, Vec<f64>, f64)> {
    let n = state.case.side();
    let cells = state.gas.geometry().cells();
    if cells.len() != n.pow(3)
        || state.gas.cells().len() != cells.len()
        || state.dm.len() != cells.len()
    {
        return Err("volume inventory".into());
    }
    let coords: Vec<_> = cells[..n].iter().map(|c| c.generator.position[0]).collect();
    let gaps: Vec<_> = (0..n)
        .map(|i| wrap(coords[(i + 1) % n] - coords[i]))
        .collect();
    if gaps.iter().any(|&v| !(v > 0. && v < 0.5)) {
        return Err("invalid moving slab order".into());
    }
    let mut edges = vec![coords[0] - 0.5 * gaps[n - 1]];
    let mut masses = vec![0.; n];
    let mut error = 0_f64;
    let h = 1. / n as f64;
    for i in 0..n {
        let width = 0.5 * (gaps[(i + n - 1) % n] + gaps[i]);
        edges.push(edges[i] + width);
        let x = 0.5 * (edges[i] + edges[i + 1]);
        let m = state.gas.cells()[i].conserved[0];
        let dm_x = state.dm[i].position()[0];
        for j in (i..cells.len()).step_by(n) {
            let cell = &cells[j];
            if cell.generator.id.entity() != EntityId::new(1, j as u64) {
                return Err("invalid slab ordering".into());
            }
            let center = plus(cell.generator.position, cell.centroid_offset);
            let p = state.dm[j].position();
            let mass = state.gas.cells()[j].conserved[0];
            let y = (j / n % n) as f64 * h;
            let z = (j / n / n) as f64 * h;
            for e in [
                delta(center[0], x),
                delta(center[1], y + 0.5 * h),
                delta(center[2], z + 0.5 * h),
                delta(p[0], dm_x),
                delta(p[1], y),
                delta(p[2], z),
                mass / m - 1.,
                cell.volume / (width * h * h) - 1.,
                state.dm[j].mass() / state.case.point_mass() - 1.,
            ] {
                if !e.is_finite() || e.abs() > 1e-10 {
                    return Err("volume gravity requires transverse symmetry".into());
                }
                error = error.max(e.abs());
            }
            masses[i] += mass;
        }
    }
    Ok((edges, masses, error))
}

pub(super) fn field(state: &State, mesh: &ParticleMesh) -> Result<Field> {
    let (edges, masses, spread) = geometry(state)?;
    let n = masses.len();
    let count = state.dm.len();
    let particles: Vec<_> = state
        .dm
        .iter()
        .map(|p| (p.position()[0], p.mass()))
        .collect();
    let planes =
        periodic_plane_gravity(1., 1., state.grid.softening(), &edges, &masses, &particles)?;
    let dark = State::point_field_split(&state.dm, mesh, state.clock.is_some())?;
    let mut rows = Vec::with_capacity(n);
    let mut acceleration = Vec::with_capacity(2 * count);
    let mut potential = Vec::with_capacity(2 * count);
    for (i, &mass) in masses.iter().enumerate() {
        let gg = planes.gas_from_gas[i];
        let gd = planes.gas_from_particles[i];
        let dg = planes.particles_from_gas[i];
        rows.push([
            mass,
            particles[i].0,
            gg.acceleration,
            gg.potential,
            gd.acceleration,
            gd.potential,
            dg.acceleration,
            dg.potential,
            dark.acceleration[i][0],
            dark.potential[i],
        ]);
    }
    for i in 0..count {
        let gg = planes.gas_from_gas[i % n];
        let gd = planes.gas_from_particles[i % n];
        acceleration.push([gg.acceleration + gd.acceleration, 0., 0.]);
        potential.push(gg.potential + gd.potential);
    }
    let slow = dark.slow.map(|long| {
        let mut outer = Vec::with_capacity(2 * count);
        outer.extend_from_slice(&acceleration);
        for (mut g, dg) in long.into_iter().zip(&planes.particles_from_gas) {
            g[0] += dg.acceleration;
            outer.push(g);
        }
        outer
    });
    for (i, dg) in planes.particles_from_gas.iter().enumerate() {
        let mut g = dark.acceleration[i];
        g[0] += dg.acceleration;
        acceleration.push(g);
        potential.push(dark.potential[i] + dg.potential);
    }
    let sums = [
        planes.gas_self_energy,
        planes.cross_energy,
        dark.tree,
        spread,
    ];
    Ok(Field {
        slow,
        acceleration,
        potential,
        mesh_pair: dark.mesh_pair,
        mesh_self: dark.mesh_self,
        // The original ledger expects everything outside the particle PM pair term.
        tree: dark.tree + planes.gas_self_energy + planes.cross_energy,
        volume: Some(Diagnostics { sums, rows }),
    })
}
