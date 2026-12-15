//! Single-writer fluxes on the finite-time union. A cross-rank frame
//! binds the ordered face list (including windings) and mesh quadrature.
use super::super::{SweepExchange3, apply_correction};
use super::*;
use mhd_io::{Decoder, seal, unseal};

const FRAME: u64 = 0x5357_4545_5000_0001;

impl<L: Reductions> LocalSweeps3<'_, L> {
    /// Only the canonical left producer evaluates a row. Consumers check
    /// the digest of their own face keys and verify the frame before use.
    pub(super) fn publish<const N: usize>(
        &self,
        compute: impl Fn(&FaceKey3, &Bond) -> Result<[f64; N]>,
    ) -> Result<Vec<[f64; N]>> {
        let rank = self.layout.rank();
        let size = self.layout.ranks().get();
        let mut sends = vec![Vec::new(); size];
        let mut receives = vec![Vec::new(); size];
        let mut rows = vec![[0.; N]; self.bonds.len()];
        let mut valid = true;
        for (i, (key, b)) in self.bonds.iter().enumerate() {
            let [src, dst] = b.ordinals.map(|j| self.plan.owners[j]);
            if src == rank {
                match compute(key, b) {
                    Ok(row) if row.iter().all(|v| v.is_finite()) => rows[i] = row,
                    _ => valid = false,
                }
                if dst != rank {
                    sends[dst].push((i, key, b));
                }
            } else {
                receives[src].push((i, key, b));
            }
        }
        check(self.layout, valid)?;
        let identity = |src, dst, ordered: &[(usize, &FaceKey3, &Bond)]| {
            let mut keys = Encoder::new();
            keys.bytes(&self.generation);
            keys.usize(src);
            keys.usize(dst);
            keys.usize(N);
            keys.usize(ordered.len());
            for &(_, key, b) in ordered {
                let FaceKey3::Interior { hi_image, .. } = key else {
                    unreachable!("periodic")
                };
                for i in b.ordinals {
                    keys.usize(i);
                }
                for x in hi_image.0 {
                    keys.u64(x as u64);
                }
                keys.floats(&[b.row.raw, b.row.weight, b.row.correction]);
            }
            digest(&[&keys.finish()])
        };
        let outgoing = sends
            .iter()
            .enumerate()
            .map(|(dst, ordered)| {
                if ordered.is_empty() {
                    return vec![];
                }
                let mut body = Encoder::new();
                body.bytes(&identity(rank, dst, ordered));
                for &(j, _, _) in ordered {
                    body.floats(&rows[j]);
                }
                seal(FRAME, &body.finish())
            })
            .collect::<Vec<_>>();
        let incoming = self
            .layout
            .peer_messages(&outgoing)
            .map_err(SweepError3::Distribution)?;
        let mut decode = || -> std::result::Result<(), String> {
            if incoming.len() != size {
                return Err("incorrect sweep peer count".into());
            }
            for (src, ordered) in receives.iter().enumerate() {
                if ordered.is_empty() && incoming[src].is_empty() {
                    continue;
                }
                let mut d = Decoder::new(unseal(&incoming[src], FRAME)?);
                if ordered.is_empty() || d.bytes()? != identity(src, rank, ordered) {
                    return Err("mismatched sweep peer or quadrature".into());
                }
                for &(j, _, _) in ordered {
                    rows[j] = d.floats()?;
                    if !rows[j].iter().all(|v| v.is_finite()) {
                        return Err("nonfinite swept exchange".into());
                    }
                }
                d.finish()?;
            }
            Ok(())
        };
        let result = decode();
        self.layout
            .agree(&[u8::from(result.is_ok())])
            .map_err(SweepError3::Distribution)?;
        result.map_err(SweepError3::Distribution)?;
        Ok(rows)
    }

    /// Input densities are owned rows only. Supply one integrated ALE
    /// exchange per produced face. Returned increments belong to this rank,
    /// with the corrected exchanges retained on both incident ranks.
    pub fn exchanges<const N: usize>(
        &self,
        physical: &BTreeMap<FaceKey3, [f64; N]>,
        old: &BTreeMap<CellId, [f64; N]>,
        predicted: Option<&BTreeMap<CellId, [f64; N]>>,
    ) -> Result<SweepExchange3<N>> {
        let mut tag = Encoder::new();
        tag.bytes(&self.generation);
        tag.usize(N);
        self.layout
            .agree(&tag.finish())
            .map_err(SweepError3::Distribution)?;
        let valid = |state: &BTreeMap<CellId, [f64; N]>| {
            self.owners.iter().eq(state.keys()) && state.values().flatten().all(|x| x.is_finite())
        };
        check(
            self.layout,
            N > 0
                && self.produced().map(|(k, _)| k).eq(physical.keys())
                && predicted.is_some() != self.predictor
                && valid(old)
                && predicted.is_none_or(valid),
        )?;
        let route = self.route::<N>()?;
        let halo = |state: &BTreeMap<CellId, [f64; N]>| {
            let rows = state.values().copied().collect::<Vec<_>>();
            match &route {
                Some(r) => r.apply(&rows).map_err(SweepError3::Distribution),
                None => Ok(rows),
            }
        };
        let initial = halo(old)?;
        let provisional = predicted.map(halo).transpose()?;
        let flux = self.publish(|key, b| {
            let mut v = physical[key];
            if b.ordinals[0] != b.ordinals[1] {
                let [l, r] = b.slots;
                let pair = provisional.as_ref().map(|p| (&p[l], &p[r]));
                apply_correction(&mut v, b.row.correction, &initial[l], &initial[r], pair);
            }
            Ok(v)
        })?;
        let mut sums = vec![[Sum::default(); N]; self.owners.len()];
        for (b, row) in self.bonds.values().zip(&flux) {
            if b.ordinals[0] == b.ordinals[1] {
                continue;
            }
            for (i, sign) in b.incidences() {
                for (acc, &x) in sums[i].iter_mut().zip(row) {
                    acc.add(-sign * x);
                }
            }
        }
        let increments: Vec<_> = sums.into_iter().map(|row| row.map(Sum::get)).collect();
        check(
            self.layout,
            increments.iter().flatten().all(|v| v.is_finite()),
        )?;
        Ok(SweepExchange3 {
            faces: self.bonds.keys().copied().zip(flux).collect(),
            cell_increments: self.owners.iter().copied().zip(increments).collect(),
        })
    }
}
