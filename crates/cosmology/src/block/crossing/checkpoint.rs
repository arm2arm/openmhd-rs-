//! An optional companion to a synchronized particle snapshot. The current
//! force is already available on restart. Bind to it, and reconstruct the
//! PM term independently so a rounded total never enters a split kick.
use super::{ComovingSystem, History};
use crate::block::Endpoint;
use mhd_io::{Decoder, Encoder, digest_rows, seal, unseal};
use std::sync::Arc;

const VERSION: u64 = u64::from_le_bytes(*b"C1CLK001");
const TREE_VERSION: u64 = u64::from_le_bytes(*b"C1TRC001");

impl ComovingSystem {
    fn crossing_version(&self) -> u64 {
        if self.mesh.opening.is_some() {
            TREE_VERSION
        } else {
            VERSION
        }
    }

    fn crossing_binding(&self, eta: f64, maximum_bin: u8, cap: f64) -> Result<[u8; 32], String> {
        if !eta.is_finite() || eta <= 0. || maximum_bin > 16 || !cap.is_finite() || cap <= 0. {
            return Err("invalid crossing clock settings".into());
        }
        let kernel = self.mesh.short_kernel().ok_or("missing Gaussian split")?;
        let mut h = Encoder::new();
        if let Some(opening) = self.mesh.opening {
            h.string("tree-bidirectional-v1");
            h.float(opening.theta);
            h.boolean(match opening.order {
                crate::Multipole::Monopole => false,
                crate::Multipole::Quadrupole => true,
            });
            h.usize(opening.lanes.get());
        } else {
            // Keep the original direct checkpoint binding byte for byte.
            h.string("direct-bidirectional-v1");
        }
        h.floats(&self.background.parameters());
        h.float(self.mesh.box_length());
        h.usize(self.mesh.cells_per_axis());
        h.boolean(self.mesh.uses_tsc());
        h.float(self.mesh.comoving_softening().ok_or("missing softening")?);
        h.float(kernel.inv_diameter);
        h.float(kernel.cutoff);
        h.float(self.scale_factor);
        h.float(eta);
        h.usize(maximum_bin.into());
        h.float(cap);
        h.usize(self.particles.len());
        Ok(digest_rows(
            &[&h.finish()],
            self.particles.iter().zip(&self.force),
            |w, (p, g)| {
                let id = p.id().entity();
                w.u64(id.namespace());
                w.u64(id.counter());
                w.float(p.mass());
                w.floats(&p.position());
                w.floats(&p.canonical_momentum());
                w.floats(g);
            },
        ))
    }

    /// Save a crossing clock after a successful [`Self::block_step_to_crossing`].
    /// Supply the configured PM cap in ln(a), even for a clipped last step.
    /// The caller must also retain the matching synchronized particles.
    pub fn crossing_clock_checkpoint(&self, max_log_step: f64) -> Result<Vec<u8>, String> {
        let history = self
            .block_mesh_force
            .as_ref()
            .and_then(|e| e.history.as_ref())
            .ok_or("no crossing clock to save")?;
        let binding = self.crossing_binding(history.eta, history.maximum, max_log_step)?;
        validate_width(history.width, max_log_step)?;
        let mut w = Encoder::new();
        w.bytes(&binding);
        w.float(history.width);
        w.bytes(&history.bins);
        for position in history.index.positions() {
            w.floats(position);
        }
        Ok(seal(self.crossing_version(), &w.finish()))
    }

    /// Restore the previous opening on the matching synchronized system.
    /// Check every input before replacing cached state. Use trusted records.
    /// SHA-256 detects corruption but does not authenticate the author.
    pub fn restore_crossing_clock(
        &mut self,
        data: &[u8],
        eta: f64,
        maximum_bin: u8,
        max_log_step: f64,
    ) -> Result<(), String> {
        let mut r = Decoder::new(unseal(data, self.crossing_version())?);
        if r.bytes()? != self.crossing_binding(eta, maximum_bin, max_log_step)? {
            return Err("crossing clock settings or synchronized state mismatch".into());
        }
        let width = r.float()?;
        validate_width(width, max_log_step)?;
        let bins = r.bytes()?;
        if bins.len() != self.particles.len() || bins.iter().any(|&b| b > maximum_bin) {
            return Err("invalid crossing proposals".into());
        }
        let mut opening = self.particles.clone();
        let length = self.mesh.box_length();
        for p in &mut opening {
            p.position = r.floats()?;
            if !p.position.iter().all(|&x| (0.0..length).contains(&x)) {
                return Err("invalid crossing opening position".into());
            }
        }
        r.finish()?;
        let index = self
            .mesh
            .short_range(&opening)
            .map_err(|e| e.to_string())?
            .ok_or("missing opening index")?;
        let history = History {
            index: Arc::new(index),
            bins: bins.to_vec(),
            eta,
            maximum: maximum_bin,
            width,
        };
        // A tree constructor already holds both force components. Attach
        // history only after all fallible decoding and indexing succeeds.
        if self.mesh.opening.is_some() {
            if let Some(endpoint) = &mut self.block_mesh_force {
                if endpoint.tree.is_none() {
                    return Err("missing reciprocal tree impulse".into());
                }
                endpoint.history = Some(history);
                return Ok(());
            }
            // A global step may have discarded the split cache.
            let (force, endpoint) = Endpoint::initial(
                &self.mesh,
                &self.particles,
                self.background.gravitational_constant(),
            )
            .map_err(|e| e.to_string())?;
            if !force
                .iter()
                .zip(&self.force)
                .all(|(a, b)| a.map(f64::to_bits) == b.map(f64::to_bits))
            {
                return Err("inconsistent reconstructed TreePM force".into());
            }
            let mut endpoint = endpoint.ok_or("missing reciprocal tree endpoint")?;
            endpoint.history = Some(history);
            self.block_mesh_force = Some(endpoint);
        } else {
            let long = self
                .mesh
                .mesh_forces(&self.particles, self.background.gravitational_constant())
                .map_err(|e| e.to_string())?;
            self.block_mesh_force = Some(Endpoint {
                long,
                tree: None,
                history: Some(history),
            });
        }
        Ok(())
    }
}

fn validate_width(width: f64, cap: f64) -> Result<(), String> {
    if !width.is_finite() || width <= 0. || width - cap > 64. * f64::EPSILON * cap.max(1.) {
        return Err("invalid crossing clock width".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{ComovingParticle, EntityId, FlatLambdaCdm, ParticleId, ParticleMesh};

    fn mesh() -> ParticleMesh {
        ParticleMesh::gaussian_split_tsc(32, 1., 0.01).unwrap()
    }

    fn synchronized() -> ComovingSystem {
        let bg = FlatLambdaCdm::new(1., 0.3, 1.).unwrap();
        let particles = [0.98, 0.002, 0.4]
            .into_iter()
            .enumerate()
            .map(|(i, x)| {
                ComovingParticle::from_canonical_momentum(
                    ParticleId::new(EntityId::new(7, 3 * i as u64 + 1)),
                    bg.mean_density_today() / 3.,
                    [x, 0.4, 0.5],
                    [0.02, -0.01, 0.03],
                )
                .unwrap()
            })
            .collect();
        let mut s = ComovingSystem::new(bg, mesh(), 1., particles).unwrap();
        assert!(s.crossing_clock_checkpoint(0.001).is_err());
        s.block_step_to_crossing(1.0001, 0.01, 12, &[]).unwrap();
        s
    }

    #[test]
    fn exact_restart_including_clipped_opening() {
        let mut s = synchronized();
        let raw = s.crossing_clock_checkpoint(0.001).unwrap();
        let mut r =
            ComovingSystem::new(s.background, mesh(), s.scale_factor, s.particles.clone()).unwrap();
        r.restore_crossing_clock(&raw, 0.01, 12, 0.001).unwrap();
        assert_eq!(r.crossing_clock_checkpoint(0.001).unwrap(), raw);
        let ids = s.particles.iter().map(|p| p.id()).collect::<Vec<_>>();
        for (end, compared) in [(1.0001f64.powi(2), true), (1.0005, false)] {
            let (a, t, ca) = s.block_step_to_crossing(end, 0.01, 12, &ids).unwrap();
            let (b, u, cb) = r.block_step_to_crossing(end, 0.01, 12, &ids).unwrap();
            assert_eq!(a, b);
            assert_eq!(t, u);
            assert_eq!((ca.compared, cb.compared), (compared, compared));
            assert_eq!(
                (ca.inward, ca.outward, ca.retained),
                (cb.inward, cb.outward, cb.retained)
            );
            assert_eq!(
                s.crossing_clock_checkpoint(0.001).unwrap(),
                r.crossing_clock_checkpoint(0.001).unwrap()
            );
        }
    }

    #[test]
    fn reject_other_id_mass_position_or_momentum() {
        let s = synchronized();
        let raw = s.crossing_clock_checkpoint(0.001).unwrap();
        for change in 0..5 {
            let mut p = s.particles.clone();
            match change {
                0 => p[0].id = ParticleId::new(EntityId::new(6, 1)),
                1 => p[0].id = ParticleId::new(EntityId::new(7, 2)),
                2 => p[0].mass = p[0].mass.next_up(),
                3 => p[0].position[0] = p[0].position[0].next_up(),
                _ => p[0].canonical_momentum[0] = p[0].canonical_momentum[0].next_up(),
            }
            let mut other = ComovingSystem::new(s.background, mesh(), s.scale_factor, p).unwrap();
            assert!(other.restore_crossing_clock(&raw, 0.01, 12, 0.001).is_err());
            assert!(other.block_mesh_force.is_none());
        }
    }

    #[test]
    fn reject_mesh_epoch_background_and_policy_mismatches() {
        let mut s = synchronized();
        let raw = s.crossing_clock_checkpoint(0.001).unwrap();
        for (eta, max, cap) in [(0.01, 11, 0.001), (0.02, 12, 0.001), (0.01, 12, 0.002)] {
            assert!(s.restore_crossing_clock(&raw, eta, max, cap).is_err());
            assert_eq!(s.crossing_clock_checkpoint(0.001).unwrap(), raw);
        }
        let mut other = ComovingSystem::new(
            s.background,
            mesh(),
            s.scale_factor.next_up(),
            s.particles.clone(),
        )
        .unwrap();
        assert!(other.restore_crossing_clock(&raw, 0.01, 12, 0.001).is_err());
        let bg = FlatLambdaCdm::new(1., 0.3, 1.0f64.next_up()).unwrap();
        let mut other =
            ComovingSystem::new(bg, mesh(), s.scale_factor, s.particles.clone()).unwrap();
        assert!(other.restore_crossing_clock(&raw, 0.01, 12, 0.001).is_err());
        for grid in [
            ParticleMesh::gaussian_split(32, 1., 0.01).unwrap(),
            ParticleMesh::gaussian_split_tsc(32, 1., 0.02).unwrap(),
            ParticleMesh::gaussian_split_tsc(34, 1., 0.01).unwrap(),
            mesh().with_short_cutoff(6.).unwrap(),
        ] {
            let mut other =
                ComovingSystem::new(s.background, grid, s.scale_factor, s.particles.clone())
                    .unwrap();
            assert!(other.restore_crossing_clock(&raw, 0.01, 12, 0.001).is_err());
        }
    }

    #[test]
    fn invalid_file_never_replaces_live_history() {
        let mut s = synchronized();
        let raw = s.crossing_clock_checkpoint(0.001).unwrap();
        let payload = unseal(&raw, VERSION).unwrap();
        let mut corrupt = raw.clone();
        corrupt[48] ^= 1;
        let mut files = vec![
            vec![],
            raw[..raw.len() - 1].to_vec(),
            corrupt,
            seal(VERSION + 1, payload),
        ];
        // Include malformed records that have a valid outer checksum.
        let mut reader = Decoder::new(payload);
        let binding = reader.bytes().unwrap();
        for (width, bin, coord, extra) in [
            (0., 1, 0.5, false),
            (0.0001, 13, 0.5, false),
            (0.0001, 1, f64::NAN, false),
            (0.0001, 1, 1., false),
            (0.0001, 1, 0.5, true),
        ] {
            let mut w = Encoder::new();
            w.bytes(binding);
            w.float(width);
            w.bytes(&[bin; 3]);
            for _ in 0..3 {
                w.floats(&[coord; 3]);
            }
            if extra {
                w.u64(42);
            }
            files.push(seal(VERSION, &w.finish()));
        }
        for file in files {
            assert!(s.restore_crossing_clock(&file, 0.01, 12, 0.001).is_err());
            assert_eq!(s.crossing_clock_checkpoint(0.001).unwrap(), raw);
        }
    }
}

#[cfg(test)]
mod repeated;
