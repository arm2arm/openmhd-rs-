//! In-memory synchronized restart. The caller routes rows by ordinal;
//! a record carries both ID words and a seal bound to the exact trajectory.
//! The portable checkpoint file format belongs to #558.
use super::*;
use mhd_io::{Decoder, seal, unseal};

const ROW: u64 = 0x557200;

/// Shared descriptor. Only the immutable prescribed path and scalar
/// continuation data survive. Never retains the old epoch or its ghosts.
#[derive(Clone)]
pub struct WaveRestart3 {
    path: Arc<Path>,
    generation: u64,
    last_trial: u64,
    step: usize,
    origin: AuxiliaryOrigin3,
    gauge: Vec3,
    depth: Option<usize>,
}

impl WaveRestart3 {
    fn stamp(&self) -> [u8; 32] {
        let mut h = Encoder::new();
        h.bytes(&self.path.identity);
        h.u64(self.generation);
        h.u64(self.last_trial);
        h.usize(self.step);
        h.floats(&self.origin.position);
        for x in self.origin.winding.0 {
            h.u64(x as u64)
        }
        h.floats(&self.gauge);
        h.boolean(self.depth.is_some());
        h.usize(self.depth.unwrap_or(0));
        mhd_io::digest(&[&h.finish()])
    }

    /// The new owner's contiguous slice in increasing persistent ID order.
    pub fn rows(&self, rank: usize, size: usize) -> Result<Range<usize>> {
        if rank >= size {
            return Err("invalid wave rank".into());
        }
        let b = bounds(self.path.base.sites().len(), size)?;
        Ok(b[rank]..b[rank + 1])
    }

    /// Read exactly the new owner's records. A bad record on any rank
    /// rejects the entire migration before rebuilding any stage.
    pub fn resume(
        &self,
        generation: u64,
        rows: impl IntoIterator<Item = impl AsRef<[u8]>>,
    ) -> Result<OwnedWave3> {
        let p = peers::current().ok_or("wave restart outside peer scope")?;
        let rank = p.rank();
        let signature = self.stamp();
        PeerLayout::new(p.clone()).agree(&signature)?;
        let bounds = bounds(self.path.base.sites().len(), p.size())?;
        let own = bounds[rank]..bounds[rank + 1];
        let parse = || -> Result<_> {
            if generation <= self.last_trial {
                return Err("stale wave restart".into());
            }
            let mut rows = rows.into_iter();
            let mut state = Vec::with_capacity(own.len());
            let mut history: Vec<projection::Parts> = (0..self.depth.unwrap_or(0))
                .map(|_| std::array::from_fn(|_| Vec::with_capacity(own.len())))
                .collect();
            for i in own {
                let packet = rows.next().ok_or("missing wave restart row")?;
                let mut d = Decoder::new(unseal(packet.as_ref(), ROW)?);
                if d.bytes()? != signature || d.usize()? != i {
                    return Err("wrong wave restart position".into());
                }
                wire::check_id(&mut d, self.path.base.sites()[i].id)?;
                let s = CellState3 {
                    conserved: d.floats()?,
                    potential: d.floats()?,
                    phi: d.float()?,
                };
                if !s
                    .conserved
                    .iter()
                    .chain(&s.potential)
                    .chain([&s.phi])
                    .all(|x| x.is_finite())
                {
                    return Err("nonfinite wave restart".into());
                }
                state.push(s);
                for part in history.iter_mut().flatten() {
                    let v = d.floats()?;
                    if !v.iter().all(|x| x.is_finite()) {
                        return Err("nonfinite projection history".into());
                    }
                    part.push(v);
                }
                d.finish()?;
            }
            if rows.next().is_some() {
                return Err("extra restart row".into());
            }
            let earlier = self
                .depth
                .map(|_| projection::Earlier(history.into_iter().map(Arc::new).collect()));
            Ok((state, earlier))
        };
        let (state, earlier) = vote(&*p, parse())?;
        let stamp = Stamp {
            generation,
            step: self.step as u64,
            trial: generation,
            stage: 0,
        };
        let accepted = OwnedWave3::open(
            &self.path,
            &p,
            &bounds,
            stamp,
            state,
            earlier,
            self.origin,
            self.gauge,
        )?;
        Ok(OwnedWave3 {
            rank,
            path: self.path.clone(),
            bounds,
            accepted,
            last_trial: generation,
        })
    }
}

impl OwnedWave3 {
    pub fn rows(&self) -> Range<usize> {
        self.bounds[self.rank]..self.bounds[self.rank + 1]
    }

    pub fn restart(&self) -> WaveRestart3 {
        let a = &self.accepted;
        WaveRestart3 {
            path: self.path.clone(),
            generation: a.generation,
            last_trial: self.last_trial,
            step: a.step,
            origin: a.origin,
            gauge: a.gauge,
            depth: a.earlier.as_ref().map(|h| h.0.len()),
        }
    }

    /// Emit one sealed owned record at a time, omitting derived fields.
    pub fn restart_rows(&self) -> impl Iterator<Item = (usize, Vec<u8>)> + '_ {
        let signature = self.restart().stamp();
        self.rows().enumerate().map(move |(k, i)| {
            let mut w = Encoder::new();
            w.bytes(&signature);
            w.usize(i);
            wire::put_id(&mut w, self.path.base.sites()[i].id);
            let s = self.cells()[k];
            w.floats(&s.conserved);
            w.floats(&s.potential);
            w.float(s.phi);
            if let Some(history) = &self.accepted.earlier {
                for parts in &history.0 {
                    for part in parts.iter() {
                        w.floats(&part[k]);
                    }
                }
            }
            (i, seal(ROW, &w.finish()))
        })
    }
}
