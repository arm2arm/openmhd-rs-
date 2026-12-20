//! The persistent state is the last accepted fit, never an interpolation
//! from an intermediate gas tick. All five force samples use the same origin.
use super::{DT, LIMIT, LOWER, Particle, ParticleMesh, PeriodicMhd3, Result, UPPER, Vec3, masses};
use cosmology::{CicAnchor, CicBalance, CicOrigin, CicWindow, RemapReport, VolumeCic};
use mhd_core::dot;
use mhd_io::{Decoder, Encoder, seal, unseal};
use mhd_vector_pot::moving3::{CellEdit3, local_steps::AdaptiveSteps3};
use moving_mesh::three_d::Image3;

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Law {
    Original,
    Quarter,
    Transport,
    Band { limit: usize, paired: bool },
}

impl Law {
    pub(super) fn parse(mode: &str) -> (Self, usize, &str) {
        for (prefix, side) in [("live4-", 4), ("live8-", 8), ("live16-", 16)] {
            if let Some(schedule) = mode.strip_prefix(prefix) {
                for (prefix, limit, paired) in [
                    ("single1-", 1, false),
                    ("pair1-", 1, true),
                    ("single3-", 3, false),
                    ("pair3-", 3, true),
                ] {
                    if let Some(s) = schedule.strip_prefix(prefix) {
                        return (Self::Band { limit, paired }, side, s);
                    }
                }
                return (Self::Transport, side, schedule);
            }
        }
        if let Some(schedule) = mode.strip_prefix("quarter-") {
            (Self::Quarter, 8, schedule)
        } else {
            (Self::Original, 8, mode)
        }
    }

    pub(super) fn fitted(self) -> bool {
        matches!(self, Self::Transport | Self::Band { .. })
    }

    fn apply(self, rows: VolumeCic<'_>) -> Result<VolumeCic<'_>> {
        Ok(match self {
            Self::Band {
                limit,
                paired: true,
            } => rows.with_interlaced_band(limit)?,
            Self::Band {
                limit,
                paired: false,
            } => rows.with_band(limit, CicWindow::Compensated)?,
            _ => rows,
        })
    }

    fn write_key(self, w: &mut Encoder) {
        if let Self::Band { limit, paired } = self {
            w.bytes(b"quarter-band-cic-v1");
            w.usize(limit);
            w.boolean(paired);
        } else {
            w.bytes(b"quarter-volume-cic-v1");
        }
    }

    fn matches_key(self, r: &mut Decoder<'_>) -> Result<bool> {
        Ok(if let Self::Band { limit, paired } = self {
            r.bytes()? == b"quarter-band-cic-v1" && r.usize()? == limit && r.boolean()? == paired
        } else {
            r.bytes()? == b"quarter-volume-cic-v1"
        })
    }

    pub(super) fn fixture(self) -> &'static str {
        if self == Self::Original {
            "nonlinear"
        } else {
            "nonlinear-quarter"
        }
    }
}

struct Fit<'a> {
    index: usize,
    factors: CicBalance<'a>,
    origin: CicOrigin,
}

pub(super) struct Source<'a> {
    mesh: &'a ParticleMesh,
    law: Law,
    fit: Option<Fit<'a>>,
}

impl<'a> Source<'a> {
    pub(super) fn new(mesh: &'a ParticleMesh, law: Law, gas: &PeriodicMhd3) -> Result<Self> {
        let fit = if law.fitted() {
            Some(Fit {
                index: 0,
                factors: CicBalance::new(mesh, LIMIT)?,
                origin: CicOrigin::new(gas.geometry())?,
            })
        } else {
            None
        };
        Ok(Self { mesh, law, fit })
    }

    pub(super) fn weights(&self, s: &PeriodicMhd3, m: &[f64]) -> Result<VolumeCic<'a>> {
        let Some(fit) = &self.fit else {
            return Ok(self.mesh.volume_cic(s.geometry(), LIMIT)?);
        };
        let (_, weights) = fit
            .factors
            .transported(&fit.origin, s.geometry(), m, LIMIT)?;
        self.law.apply(weights)
    }

    pub(super) fn reference(&self, s: &PeriodicMhd3) -> Result<VolumeCic<'a>> {
        self.law.apply(self.mesh.volume_cic(s.geometry(), LIMIT)?)
    }

    pub(super) fn edit(
        &mut self,
        gas: &mut AdaptiveSteps3,
        index: usize,
    ) -> Result<(Vec<CellEdit3>, RemapReport)> {
        let empty = RemapReport {
            iterations: 0,
            residual: 0.,
        };
        let Some(prior) = &self.fit else {
            return Ok((gas.adapt_mass(LOWER, UPPER, 1)?, empty));
        };
        let (edits, candidate) = gas.adapt_mass_coupled(LOWER, UPPER, 1, |old, new| {
            if old.time() != index as f64 * DT || new.time() != old.time() {
                return Err("PM remap at wrong time".into());
            }
            let m = masses(old);
            let (current, weights) =
                prior
                    .factors
                    .transported(&prior.origin, old.geometry(), &m, LIMIT)?;
            let target = weights.gas_nodes(old.geometry(), &m)?;
            let g = new.geometry();
            let m = masses(new);
            let (factors, report) = current.remap(g, &m, &target, LIMIT, 2048)?;
            let origin = CicOrigin::new(g)?;
            let (_, weights) = factors.transported(&origin, g, &m, LIMIT)?;
            let deposit = weights.gas_nodes(g, &m)?;
            if deposit.len() != target.len()
                || deposit
                    .iter()
                    .zip(target)
                    .any(|(x, t)| (x / t - 1.).abs() > 1e-12)
            {
                return Err("PM remap changed deposited mass".into());
            }
            Ok((
                Fit {
                    index,
                    factors,
                    origin,
                },
                report,
            ))
        })?;
        let report = if let Some((accepted, report)) = candidate {
            self.fit = Some(accepted);
            report
        } else {
            empty
        };
        Ok((edits, report))
    }

    /// Compare fresh fields at identical gas and particle states, independently
    /// of the weighted impulse from the held pair schedule.
    pub(super) fn comparison(&self, gas: &PeriodicMhd3, dm: &[Particle]) -> Result<[f64; 2]> {
        let m = masses(gas);
        let g = gas.geometry();
        let raw = self.reference(gas)?.forces(g, &m, dm, 1.)?;
        let active = self.weights(gas, &m)?.forces(g, &m, dm, 1.)?;
        Ok([
            rms(&raw.gas, &active.gas)?,
            rms(&raw.particles, &active.particles)?,
        ])
    }

    pub(super) fn checkpoint(
        &self,
        gas: &AdaptiveSteps3,
        dm: &[Particle],
        index: usize,
        fine: bool,
    ) -> Result<Vec<u8>> {
        let inner = super::save(gas, dm, index, fine)?;
        if self.law == Law::Original {
            return Ok(inner);
        }
        let mut w = Encoder::new();
        self.law.write_key(&mut w);
        w.usize(self.mesh.cells_per_axis());
        w.float(self.mesh.box_length());
        w.boolean(self.fit.is_some());
        w.bytes(&inner);
        if let Some(fit) = &self.fit {
            w.usize(fit.index);
            for &x in fit.factors.factors() {
                w.float(x);
            }
            for a in fit.origin.anchors() {
                w.u64(a.id.entity().namespace());
                w.u64(a.id.entity().counter());
                w.floats(&a.centroid);
                for n in a.winding.0 {
                    w.u64(n as u64);
                }
            }
        }
        Ok(seal(1, &w.finish()))
    }

    pub(super) fn resume(
        mesh: &'a ParticleMesh,
        law: Law,
        saved: &[u8],
        fine: bool,
    ) -> Result<(usize, AdaptiveSteps3, Vec<Particle>, Self)> {
        if law == Law::Original {
            let (i, gas, dm) = super::restore(saved, fine)?;
            let src = Self::new(mesh, law, gas.synchronized())?;
            return Ok((i, gas, dm, src));
        }
        let mut r = Decoder::new(unseal(saved, 1)?);
        if !law.matches_key(&mut r)?
            || r.usize()? != mesh.cells_per_axis()
            || r.float()? != mesh.box_length()
            || r.boolean()? != law.fitted()
        {
            return Err("wrong gravity assignment or PM grid".into());
        }
        let (i, gas, dm) = super::restore(r.bytes()?, fine)?;
        let fit = if law.fitted() {
            let index = r.usize()?;
            if index >= i {
                return Err("invalid gravity fit epoch".into());
            }
            // Both bounds come from the requested grid and validated gas.
            let nodes = mesh.cells_per_axis().pow(3);
            let b = (0..nodes)
                .map(|_| r.float())
                .collect::<std::result::Result<Vec<_>, _>>()?;
            let factors = CicBalance::from_factors(mesh, b)?;
            let g = gas.synchronized().geometry();
            let mut anchors = Vec::with_capacity(g.cells().len());
            for c in g.cells() {
                let id = c.generator.id;
                if r.u64()? != id.entity().namespace() || r.u64()? != id.entity().counter() {
                    return Err("wrong PM anchor owner".into());
                }
                anchors.push(CicAnchor {
                    id,
                    centroid: r.floats()?,
                    winding: Image3([r.u64()? as i64, r.u64()? as i64, r.u64()? as i64]),
                });
            }
            let origin = CicOrigin::restore(g, anchors)?;
            Some(Fit {
                index,
                factors,
                origin,
            })
        } else {
            None
        };
        r.finish()?;
        let src = Self { mesh, law, fit };
        if src.checkpoint(&gas, &dm, i, fine)? != saved {
            return Err("noncanonical PM state".into());
        }
        Ok((i, gas, dm, src))
    }
}

fn rms(a: &[Vec3], b: &[Vec3]) -> Result<f64> {
    if a.is_empty() || a.len() != b.len() {
        return Err("unmatched acceleration samples".into());
    }
    let sum = a
        .iter()
        .zip(b)
        .map(|(x, y)| {
            let d = std::array::from_fn(|k| x[k] - y[k]);
            dot(d, d)
        })
        .sum::<f64>();
    if !sum.is_finite() {
        return Err("nonfinite acceleration comparison".into());
    }
    Ok((sum / a.len() as f64).sqrt())
}

#[cfg(test)]
mod tests {
    use super::super::{SUB, fixture, joint};
    use super::*;

    #[test]
    fn fit_preserves_nodes_on_a_real_merge_and_rejects_a_stale_epoch() -> Result<()> {
        let mesh = ParticleMesh::new(4, 1.)?;
        let mut gas = fixture::setup_with_cap(4, Law::Transport.fixture(), [0.; 3], SUB)?;
        let mut src = Source::new(&mesh, Law::Transport, gas.synchronized())?;
        let nodes = |s: &PeriodicMhd3, source: &Source<'_>| -> Result<Vec<f64>> {
            let m = masses(s);
            Ok(source.weights(s, &m)?.gas_nodes(s.geometry(), &m)?)
        };
        let initial = nodes(gas.synchronized(), &src)?;
        let bytes = gas.checkpoint_bytes(&[])?;
        assert!(src.edit(&mut gas, 1).is_err());
        assert_eq!(gas.checkpoint_bytes(&[])?, bytes);
        let (edits, report) = src.edit(&mut gas, 0)?;
        assert_eq!(edits.len(), 1);
        assert_eq!(gas.synchronized().cells().len(), 63);
        assert!(report.iterations > 0 && report.residual <= 1e-12);
        let updated = nodes(gas.synchronized(), &src)?;
        assert_eq!(initial.len(), updated.len());
        assert!(
            initial
                .iter()
                .zip(updated)
                .all(|(a, b)| (b / a - 1.).abs() <= 1e-12)
        );
        let dm = joint::initial()?;
        let saved = src.checkpoint(&gas, &dm, 0, false)?;
        let other_mesh = ParticleMesh::new(8, 1.)?;
        for (grid, law) in [
            (&mesh, Law::Quarter),
            (&mesh, Law::Original),
            (&other_mesh, Law::Transport),
        ] {
            assert!(Source::resume(grid, law, &saved, false).is_err());
        }
        Ok(())
    }

    #[test]
    fn restart_keys_distinguish_resolution_and_sampling() -> Result<()> {
        let variants = [
            "live8-pair1-mixed-one",
            "live8-pair3-mixed-one",
            "live8-single1-mixed-one",
            "live8-single3-mixed-one",
            "live8-mixed-one",
        ];
        for variant in variants {
            let (law, side, stage) = Law::parse(variant);
            assert!(law.fitted() && side == 8 && stage == "mixed-one");
            let mut w = Encoder::new();
            law.write_key(&mut w);
            let key = w.finish();
            for other in variants {
                let mut r = Decoder::new(&key);
                assert_eq!(Law::parse(other).0.matches_key(&mut r)?, variant == other);
                if variant == other {
                    r.finish()?;
                }
            }
        }
        Ok(())
    }

    #[test]
    fn rms_requires_complete_matching_fields() -> Result<()> {
        assert_eq!(rms(&[[3., 4., 0.]], &[[0.; 3]])?, 5.);
        assert!(rms(&[], &[]).is_err());
        assert!(rms(&[[0.; 3]], &[]).is_err());
        assert!(rms(&[[f64::NAN; 3]], &[[0.; 3]]).is_err());
        Ok(())
    }
}
