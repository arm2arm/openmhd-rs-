use super::{
    AuxiliaryOrigin3, FaceSample, Hierarchy, LocalQuadrature3, LocalSteps3, Result, Schedule,
};
use crate::dual_energy::DualEnergy;
use crate::moving3::{CellState3, DualState3, PeriodicMhd3};
use mhd_io::{Decoder, Encoder, seal, unseal};
use moving_mesh::three_d::{Image3, kinetic::clock::DyadicClock3};

const FORMAT: u64 = 0x4d34_4c53_0000_0002;
const SHARED_FORMAT: u64 = 0x4d34_4c53_0000_0003;

impl LocalSteps3 {
    pub fn checkpoint_bytes(&self, metadata: &[u8]) -> Result<Vec<u8>> {
        let mut writer = Encoder::new();
        // Preserve the original wire format when using the default rule.
        let format = if self.quadrature == LocalQuadrature3::Midpoint {
            FORMAT
        } else {
            writer.boolean(self.quadrature == LocalQuadrature3::SharedStagesWide);
            SHARED_FORMAT
        };
        writer.bytes(&self.synchronized.local_parent_checkpoint(metadata)?);
        writer.boolean(self.synchronized.dual.is_some());
        if let Some(dual) = &self.synchronized.dual {
            writer.float(dual.params.cold_fraction);
            writer.float(dual.params.shock_mach);
            writer.float(dual.injected);
            writer.usize(dual.entropy.len());
            for &entropy in &dual.entropy {
                writer.float(entropy);
            }
        }
        writer.float(self.end);
        writer.float(self.cap);
        for &cap in &self.cell_caps {
            writer.float(cap);
        }
        writer.boolean(self.hierarchy.is_some());
        if let Some(h) = &self.hierarchy {
            h.encode(&mut writer);
        }
        Ok(seal(format, &writer.finish()))
    }

    pub fn from_checkpoint(bytes: &[u8]) -> Result<(Self, Vec<u8>)> {
        let (payload, shared) = match unseal(bytes, FORMAT) {
            Ok(data) => (data, false),
            Err(_) => (unseal(bytes, SHARED_FORMAT)?, true),
        };
        let mut reader = Decoder::new(payload);
        let rule = if !shared {
            LocalQuadrature3::Midpoint
        } else if reader.boolean()? {
            LocalQuadrature3::SharedStagesWide
        } else {
            LocalQuadrature3::SharedStages
        };
        let parent = reader.bytes()?;
        let dual = if reader.boolean()? {
            let params = DualEnergy {
                cold_fraction: reader.float()?,
                shock_mach: reader.float()?,
            };
            let injected = reader.float()?;
            let n = reader.count(8)?;
            let entropy = (0..n)
                .map(|_| reader.float())
                .collect::<std::result::Result<_, _>>()?;
            Some(DualState3 {
                params,
                injected,
                entropy,
            })
        } else {
            None
        };
        let (sim, metadata) = PeriodicMhd3::from_local_parent_checkpoint(parent, dual)?;
        let local = Self::new(sim, reader.float()?, reader.float()?)?.with_quadrature(rule)?;
        let caps = (0..local.cell_caps.len())
            .map(|_| reader.float())
            .collect::<std::result::Result<_, _>>()?;
        let mut local = local.with_cell_step_caps(caps)?;
        if reader.boolean()? {
            local.hierarchy = Some(Hierarchy::decode(&mut reader, &local)?);
        }
        reader.finish()?;
        Ok((local, metadata))
    }
}

impl Hierarchy {
    pub(super) fn encode(&self, w: &mut Encoder) {
        w.float(self.width);
        w.u64(u64::from(self.tick));
        w.float(self.injected);
        w.float(self.source_entropy);
        w.floats(&self.origin.position);
        for winding in self.origin.winding.0 {
            w.u64(winding as u64);
        }
        w.floats(&self.bulk);
        for (i, c) in self.cells.iter().enumerate() {
            w.u64(u64::from(self.schedule.bins[i]));
            w.floats(&c.conserved);
            w.floats(&c.potential);
            w.float(c.phi);
            w.floats(&self.pending[i]);
            w.boolean(self.shocked[i]);
            w.floats(&self.potential_rate[i]);
            w.float(self.cleaning_rate[i]);
            if !self.entropy.is_empty() {
                w.float(self.entropy[i]);
            }
        }
        for (&cursor, sample) in self.face_cursor.iter().zip(&self.face_sample) {
            w.u64(u64::from(cursor));
            w.u64(u64::from(sample.midpoint_tick));
            w.floats(&sample.flux);
            w.u64(
                sample
                    .post_shock_right
                    .map_or(0, |right| 1 + u64::from(right)),
            );
        }
    }

    fn decode(r: &mut Decoder<'_>, local: &LocalSteps3) -> Result<Self> {
        let sim = &local.synchronized;
        let width = r.float()?;
        if !width.is_finite() || width <= 0. || width > local.cap.min(local.end - sim.time) {
            return Err("invalid in-progress MHD macro duration".into());
        }
        let clock = DyadicClock3::new(sim.time, width, 1.)?;
        let ticks = clock.ticks();
        let tick = u32::try_from(r.u64()?)?;
        let schedule = Schedule::new(sim, &local.cell_caps, width)
            .map(|s| s.with_quadrature(local.quadrature))
            .filter(Schedule::mixed)
            .ok_or("invalid in-progress MHD bin assignment")?;
        if tick == 0 || tick >= ticks || tick % (ticks >> (schedule.finest + 1)) != 0 {
            return Err("invalid in-progress MHD event tick".into());
        }
        let injected = r.float()?;
        let source_entropy = r.float()?;
        let position = r.floats()?;
        let mut winding = [0; 3];
        for turn in &mut winding {
            *turn = r.u64()? as i64;
        }
        let origin = AuxiliaryOrigin3 {
            position,
            winding: Image3(winding),
        };
        let bulk = r.floats()?;
        let n = sim.state.len();
        let dual = sim.dual.is_some();
        let mut h = Self {
            width,
            clock,
            tick,
            schedule,
            injected,
            source_entropy,
            origin,
            bulk,
            cells: Vec::with_capacity(n),
            pending: Vec::with_capacity(n),
            entropy: Vec::with_capacity(if dual { n } else { 0 }),
            shocked: Vec::with_capacity(n),
            potential_rate: Vec::with_capacity(n),
            cleaning_rate: Vec::with_capacity(n),
            face_cursor: Vec::new(),
            face_sample: Vec::new(),
        };
        for &bin in &h.schedule.bins {
            if r.u64()? != u64::from(bin) {
                return Err("in-progress MHD cell bin differs from synchronized schedule".into());
            }
            h.cells.push(CellState3 {
                conserved: r.floats()?,
                potential: r.floats()?,
                phi: r.float()?,
            });
            let pending = r.floats::<6>()?;
            let shocked = r.boolean()?;
            if tick % (ticks >> bin) == 0 && (shocked || pending.iter().any(|&v| v != 0.)) {
                return Err("synchronized MHD owner has pending increments".into());
            }
            h.pending.push(pending);
            h.shocked.push(shocked);
            h.potential_rate.push(r.floats()?);
            h.cleaning_rate.push(r.float()?);
            if dual {
                let entropy = r.float()?;
                if !entropy.is_finite() || entropy <= 0. {
                    return Err("in-progress MHD cell has invalid entropy".into());
                }
                h.entropy.push(entropy);
            }
        }
        for [left, right] in h.schedule.faces.pairs() {
            let stride = ticks >> h.schedule.bins[left].max(h.schedule.bins[right]);
            let cursor = u32::try_from(r.u64()?)?;
            let midpoint_tick = u32::try_from(r.u64()?)?;
            let offset = h.schedule.sample_offset(stride, ticks);
            let expected_midpoint = if tick >= offset {
                (tick - offset) / stride * stride + stride / 2
            } else {
                0
            };
            if cursor != tick / stride * stride || midpoint_tick != expected_midpoint {
                return Err("in-progress MHD face cursor differs from event schedule".into());
            }
            let flux = r.floats::<6>()?;
            let side = match r.u64()? {
                0 => None,
                1 if dual => Some(false),
                2 if dual => Some(true),
                _ => return Err("invalid in-progress MHD face shock flag".into()),
            };
            h.face_cursor.push(cursor);
            h.face_sample.push(FaceSample {
                flux,
                post_shock_right: side,
                midpoint_tick,
            });
        }
        let domain = sim.geometry().domain();
        if !position
            .iter()
            .zip(domain.anchor)
            .zip(domain.width)
            .all(|((&x, lo), width)| x >= lo && x < lo + width)
            || ![injected, source_entropy]
                .iter()
                .chain(&bulk)
                .chain(h.pending.iter().flatten())
                .chain(h.potential_rate.iter().flatten())
                .chain(&h.cleaning_rate)
                .chain(h.cells.iter().flat_map(|c| {
                    c.conserved
                        .iter()
                        .chain(&c.potential)
                        .chain(std::iter::once(&c.phi))
                }))
                .chain(h.face_sample.iter().flat_map(|sample| &sample.flux))
                .all(|v| v.is_finite())
        {
            return Err("nonfinite state in MHD local checkpoint".into());
        }
        Ok(h)
    }
}
