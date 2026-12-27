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
            (
                if field.layer_faces.is_some() {
                    "layer_energy"
                } else {
                    "mesh_pair"
                },
                field.mesh,
            ),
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
        let extra = work.paired.columns();
        let extra = if setup.gravity == super::Gravity::PairedLayer {
            &extra[..]
        } else {
            &[]
        };
        if !fields.iter().chain(extra).all(|(_, v)| v.is_finite()) {
            return Err("nonfinite joint diagnostic".into());
        }
        let profile = setup.case == super::Case::Crossing;
        if first {
            write!(out, "{}", fields.map(|(name, _)| name).join(","))?;
            for (name, _) in extra {
                write!(out, ",{name}")?;
            }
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
        for (_, value) in extra {
            write!(out, ",{value:.17e}")?;
        }
        if profile {
            super::crossing::write(out, state, setup.side, false)?;
        }
        writeln!(out)?;
        Ok(())
    }
}

#[derive(Default)]
pub(super) struct Work {
    pub paired: super::paired::Stats,
    pub kick_error: f64,
    pub cfl: f64,
    faces: f64,
    gas: f64,
    transported: f64,
    face_error: f64,
    expansion: f64,
    defect: f64,
}

pub(super) struct Transport {
    delta: Vec<f64>,
    faces: f64,
    transported: f64,
}

/// Return the lower x layer of the physical face, even across the seam.
/// Cell identifiers are sorted independently of the direction of transport.
fn layer_edge(l: usize, r: usize, side: usize) -> Result<Option<usize>> {
    if l == r {
        Ok(None)
    } else if (l + 1) % side == r {
        Ok(Some(l))
    } else if (r + 1) % side == l {
        Ok(Some(r))
    } else {
        Err("nonadjacent gas layers".into())
    }
}

impl Transport {
    /// Positive mass travels from lo to hi. The TreePM test splits work
    /// equally. The layer reference uses the same face value on both
    /// sides. The hydro flux itself stays exactly antisymmetric.
    pub fn from_faces(
        report: &StepReport3,
        old: &Sample,
        new: &Field,
        a: f64,
        b: f64,
        mut pending: Option<&mut [f64]>,
    ) -> Result<Self> {
        let n = old.list.len() / 2;
        if new.potential.len() != old.list.len() || pending.as_ref().is_some_and(|p| p.len() != n) {
            return Err("invalid face work inventory".into());
        }
        let layers = match (&old.gravity.layer_faces, &new.layer_faces) {
            (None, None) => None,
            (Some(start), Some(end))
                if start.len() == end.len()
                    && start.len().checked_pow(3) == Some(n)
                    && start.iter().chain(end).all(|p| p.is_finite())
                    && pending.is_some() =>
            {
                Some((start, end))
            }
            _ => return Err("inconsistent layer potential inventory".into()),
        };
        let mut delta = vec![0.; n];
        let phi = |i: usize| 0.5 * (a * old.gravity.potential[i] + b * new.potential[i]);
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
                let work = row[0] * (phi(l) - phi(r));
                faces += work;
                if let Some(w) = pending.as_deref_mut() {
                    if let Some((start, end)) = layers {
                        let side = start.len();
                        let face = match layer_edge(l % side, r % side, side)? {
                            Some(i) => 0.5 * (a * start[i] + b * end[i]),
                            None => phi(l),
                        };
                        w[l] += row[0] * (phi(l) - face);
                        w[r] += row[0] * (face - phi(r));
                    } else {
                        w[l] += 0.5 * work;
                        w[r] += 0.5 * work;
                    }
                }
                transported += row[0].abs();
            }
        }
        Ok(Self {
            delta,
            faces,
            transported,
        })
    }
}

impl Work {
    pub fn measure(transport: Transport, old: &Sample, new: &Sample, a: f64, b: f64) -> Self {
        let Transport {
            delta,
            faces,
            transported,
        } = transport;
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
        Self {
            gas,
            faces,
            transported,
            face_error,
            expansion,
            defect,
            ..Self::default()
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::coupled::{Case, Serial};

    #[test]
    fn face_work_replaces_both_kicks_and_seals_the_choice() -> Result<()> {
        let args = [
            "offset",
            "4",
            "32",
            "8",
            "0",
            "--softening",
            "0.0625",
            "--face-work",
        ]
        .map(str::to_owned);
        let (opt, tail) = Setup::parse(&args)?;
        assert!(opt.face_work && tail.is_empty());
        let ordinary = Setup {
            face_work: false,
            ..opt
        };
        let m = opt.mesh()?;
        let initial = State::initial(opt)?;
        let first = initial.evaluate(&m, &Serial)?;
        let bytes = initial.checkpoint(opt)?;
        assert!(State::restore(ordinary, &bytes).is_err());
        assert!(State::restore(opt, &initial.checkpoint(ordinary)?).is_err());
        let (state, second, w) = initial.advance(opt, &m, &first, &Serial)?;
        let (unchanged, _, base) =
            State::initial(ordinary)?.advance(ordinary, &m, &first, &Serial)?;
        // A shared pre-kick and hydro solve give identical masses and momenta.
        // Cell energy must be the only state component that can differ.
        assert_eq!(w.faces, base.faces);
        assert!(w.transported > 0. && w.faces.abs() > 1e-14);
        assert!((w.faces - w.gas).abs() < 1e-14 && w.kick_error < 1e-14);
        assert!((base.gas - w.gas).abs() > 1e-14);
        let mut independent = 0.;
        for (i, (a, b)) in state
            .gas
            .cells()
            .iter()
            .zip(unchanged.gas.cells())
            .enumerate()
        {
            assert_eq!(a.conserved[..4], b.conserved[..4]);
            independent += (first.list[i].mass() - second.list[i].mass())
                * 0.5
                * (first.gravity.potential[i] + second.gravity.potential[i]);
        }
        assert!((independent - w.gas).abs() < 1e-14);
        let resumed = State::restore(opt, &state.checkpoint(opt)?)?;
        let sample = resumed.evaluate(&m, &Serial)?;
        let (next, _, _) = state.advance(opt, &m, &second, &Serial)?;
        let (replay, _, _) = resumed.advance(opt, &m, &sample, &Serial)?;
        assert_eq!(next.checkpoint(opt)?, replay.checkpoint(opt)?);
        Ok(())
    }

    #[test]
    fn two_face_orientations_share_the_same_periodic_layer_value() -> Result<()> {
        for side in [8, 16] {
            for i in 0..side {
                let j = (i + 1) % side;
                assert_eq!(super::layer_edge(i, j, side)?, Some(i));
                assert_eq!(super::layer_edge(j, i, side)?, Some(i));
                assert_eq!(super::layer_edge(i, i, side)?, None);
            }
            assert!(super::layer_edge(0, side / 2, side).is_err());
        }
        Ok(())
    }

    #[test]
    fn bad_work_rejects_the_whole_kick() -> Result<()> {
        let (mut gas, _) =
            Case::Uniform.make(4, crate::coupled::FaceReconstruction3::CartesianDriftHlld)?;
        let n = gas.cells().len();
        let forces = vec![[0.01, 0., 0.]; n];
        let before = gas.checkpoint_bytes(&[])?;
        for w in [vec![0.; n - 1], vec![f64::NAN; n], {
            let mut v = vec![0.; n];
            v[n - 1] = -1.;
            v
        }] {
            assert!(
                gas.kick_fixed_unmagnetized_gas_with_work(&forces, 0.01, &w)
                    .is_err()
            );
            assert_eq!(before, gas.checkpoint_bytes(&[])?);
        }
        let energy = gas.cells()[0].conserved[4];
        let mut work = vec![0.; n];
        work[0] = 0.5 * energy;
        gas.kick_fixed_unmagnetized_gas_with_work(&forces, 0.01, &work)?;
        assert_eq!(gas.cells()[0].conserved[4], energy + work[0]);
        assert_eq!(gas.cells()[1].conserved[4], energy);
        Ok(())
    }
}
