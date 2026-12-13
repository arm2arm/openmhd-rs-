//! Preserve the raw energy defect. Endpoint velocity work and work from
//! transporting mass between potential samples are independent measurements.
use super::{Field, PeriodicMhd3, Point, Result, Setup, State, add, dot, impulse, mode, mul, norm};
use mhd_vector_pot::moving3::StepReport3;
use moving_mesh::three_d::FaceKey3;
use std::io::Write;

pub(super) struct Sample {
    list: Vec<Point>,
    pub gravity: Field,
    gas_energy: f64,
    dm_energy: f64,
}

impl Sample {
    pub fn new(gas: &PeriodicMhd3, list: Vec<Point>, gravity: Field) -> Result<Self> {
        let n = gas.cells().len();
        if list.len() != 2 * n
            || gravity.force.len() != list.len()
            || gravity.potential.len() != list.len()
            || gas.field().iter().any(|&v| v != [0.; 3])
            || gas
                .cells()
                .iter()
                .any(|c| c.phi != 0. || c.potential != [0.; 3])
        {
            return Err("coupled gas inventory or zero-field check failed".into());
        }
        for (i, p) in list[..n].iter().enumerate() {
            if p.id().entity() != super::EntityId::new(1, i as u64) {
                return Err("unexpected gas cell order".into());
            }
        }
        let gas_energy = gas.cells().iter().map(|c| c.conserved[4]).sum();
        let dm_energy = list[n..]
            .iter()
            .map(|p| {
                let q = p.canonical_momentum();
                0.5 * p.mass() * dot(q, q)
            })
            .sum();
        Ok(Self {
            list,
            gravity,
            gas_energy,
            dm_energy,
        })
    }

    fn potential_energy(&self) -> f64 {
        self.gravity.tree + self.gravity.mesh
    }

    pub fn write(
        &self,
        out: &mut impl Write,
        setup: Setup,
        state: &State,
        work: &Work,
        first: bool,
    ) -> Result<()> {
        let list = &self.list;
        let n = list.len() / 2;
        let field = &self.gravity;
        let a = setup.a(state.step);
        let momentum = list.iter().fold([0.; 3], |v, p| {
            add(v, mul(p.canonical_momentum(), p.mass()))
        });
        let mass = |l: &[Point]| l.iter().map(Point::mass).sum::<f64>();
        let g = mode(&list[..n]);
        let d = mode(&list[n..]);
        let smallest = |f: fn(&mhd_core::Primitive) -> f64| {
            state
                .gas
                .primitives()
                .iter()
                .map(f)
                .fold(f64::INFINITY, f64::min)
        };
        let force = &field.force;
        let largest = |xs: &[[f64; 3]]| xs.iter().copied().map(norm).fold(0., f64::max);
        let speed = list
            .iter()
            .map(|p| norm(p.canonical_momentum()))
            .fold(0., f64::max);
        let half_sum = 0.5
            * list
                .iter()
                .zip(&field.potential)
                .map(|(p, v)| p.mass() * v)
                .sum::<f64>();
        let fields = [
            ("step", state.step as f64),
            ("a", a),
            ("tau", state.gas.time()),
            ("gas_mass", mass(&list[..n])),
            ("dm_mass", mass(&list[n..])),
            ("momentum", norm(momentum)),
            ("net_force", norm(impulse(list, force))),
            ("gas_force", norm(impulse(&list[..n], &force[..n]))),
            ("max_acc", largest(force)),
            ("max_speed", speed),
            ("gas_energy", self.gas_energy),
            ("dm_kinetic", self.dm_energy),
            ("mesh_pair", field.mesh),
            ("mesh_self", field.self_term),
            ("tree", field.tree),
            ("pair_identity", half_sum - self.potential_energy()),
            ("groups", field.groups as f64),
            ("covered", field.pair_count as f64),
            ("gas_cos", g[0]),
            ("gas_sin", g[1]),
            ("dm_cos", d[0]),
            ("dm_sin", d[1]),
            ("min_rho", smallest(|p| p.density)),
            ("min_p", smallest(|p| p.pressure)),
            ("energy_defect", work.defect),
            ("expansion_work", work.expansion),
            ("face_work", work.faces),
            ("gas_work", work.gas),
            ("mass_transport", work.transported),
            ("face_error", work.face_error),
            ("kick_residual", work.kick_error),
            ("cfl", work.cfl),
        ];
        if !fields.iter().all(|(_, v)| v.is_finite()) {
            return Err("nonfinite joint diagnostic".into());
        }
        let profile = setup.case == super::Case::Crossing;
        if first {
            write!(out, "{}", fields.map(|(name, _)| name).join(","))?;
            if profile {
                super::crossing::write(out, state, setup.side, true)?;
            }
            writeln!(out)?;
        }
        write!(
            out,
            "{}",
            fields.map(|(_, v)| format!("{v:.17e}")).join(",")
        )?;
        if profile {
            super::crossing::write(out, state, setup.side, false)?;
        }
        writeln!(out)?;
        Ok(())
    }
}

#[derive(Default)]
pub(super) struct Work {
    pub kick_error: f64,
    pub cfl: f64,
    faces: f64,
    gas: f64,
    transported: f64,
    face_error: f64,
    expansion: f64,
    defect: f64,
}

impl Work {
    pub fn measure(
        report: &StepReport3,
        old: &Sample,
        new: &Sample,
        a: f64,
        b: f64,
    ) -> Result<Self> {
        let n = old.list.len() / 2;
        let mut delta = vec![0.; n];
        let phi = |i: usize| 0.5 * (a * old.gravity.potential[i] + b * new.gravity.potential[i]);
        let mut faces = 0.;
        let mut transported = 0.;
        for (key, row) in &report.corrector.exchanges {
            let FaceKey3::Interior { lo, hi, .. } = key else {
                return Err("non-periodic face".into());
            };
            let index = |id: galaxy_types::CellId| -> Result<usize> {
                let i = usize::try_from(id.entity().counter())?;
                if i >= n || old.list[i].id().entity() != id.entity() {
                    return Err("unknown face owner".into());
                }
                Ok(i)
            };
            let (l, r) = (index(*lo)?, index(*hi)?);
            if l != r {
                delta[l] -= row[0];
                delta[r] += row[0];
                faces += row[0] * (phi(l) - phi(r));
                transported += row[0].abs();
            }
        }
        let face_error = delta
            .iter()
            .enumerate()
            .map(|(i, m)| (new.list[i].mass() - old.list[i].mass() - m).abs())
            .sum();
        let gas = new.gas_energy - old.gas_energy;
        let expansion = 0.5 * (b - a) * (old.potential_energy() + new.potential_energy());
        // Δ(T + E_gas + a U) - ∫ U da. Avoid subtracting the full
        // physical energy twice when the perturbation is small.
        let defect = gas
            + (new.dm_energy - old.dm_energy)
            + 0.5 * (a + b) * (new.potential_energy() - old.potential_energy());
        Ok(Self {
            gas,
            faces,
            transported,
            face_error,
            expansion,
            defect,
            ..Self::default()
        })
    }
}
