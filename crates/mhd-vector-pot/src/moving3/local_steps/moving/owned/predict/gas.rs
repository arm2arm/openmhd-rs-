//! The posted budget uses accepted face registers. The auxiliary
//! velocity uses the predicted gas. Keep these inputs separate and
//! visit both in exactly the sorted cell order of OperatorMesh3.
use super::*;
use crate::auxiliary3::DepositBlock3;
use parallel::halo::HaloRows;
use std::ops::Range;

const GAS: u64 = 0x4d33414700000007;

#[derive(Clone, Copy)]
pub(super) struct Totals {
    posted: Conservative,
    weighted: Vec3,
    volume: f64,
    minimum: [f64; 2],
}

impl Default for Totals {
    fn default() -> Self {
        Self {
            posted: [0.; 5],
            weighted: [0.; 3],
            volume: 0.,
            minimum: [f64::MAX; 2],
        }
    }
}

impl Totals {
    pub(super) fn extend(&mut self, rows: &HaloRows<12>, samples: &[VelocitySample3]) {
        for (row, sample) in rows.values().zip(samples) {
            self.posted = add(self.posted, row[2..7].try_into().unwrap());
            self.weighted = axpy(self.weighted, sample.volume, sample.velocity);
            self.volume += sample.volume;
            self.minimum[0] = self.minimum[0].min(row[10]);
            self.minimum[1] = self.minimum[1].min(row[11]);
        }
    }

    fn words(self) -> [f64; 11] {
        let mut v = [0.; 11];
        v[..5].copy_from_slice(&self.posted);
        v[5..8].copy_from_slice(&self.weighted);
        v[8] = self.volume;
        v[9..].copy_from_slice(&self.minimum);
        v
    }

    fn read(v: &[f64; 11]) -> Result<Self> {
        if !v.iter().all(|x| x.is_finite()) || v[8] < 0. || v[9] <= 0. || v[10] <= 0. {
            return Err("invalid moving gas prefix".into());
        }
        Ok(Self {
            posted: v[..5].try_into().unwrap(),
            weighted: v[5..8].try_into().unwrap(),
            volume: v[8],
            minimum: [v[9], v[10]],
        })
    }

    pub(super) fn finish(self) -> Result<(Conservative, Vec3, [f64; 2])> {
        if !self.volume.is_finite() || self.volume <= 0. {
            return Err("invalid gas volume sum".into());
        }
        let bulk = self.weighted.map(|u| u / self.volume);
        if !self.posted.iter().chain(&bulk).all(|x| x.is_finite()) {
            return Err("nonfinite moving reduction".into());
        }
        Ok((self.posted, bulk, self.minimum))
    }
}

/// The digest binds the path, its ordinal ranges, physical clock and
/// permanent IDs. The packet also names the next link and grid size.
struct Path {
    ranks: Vec<usize>,
    stamp: [u8; 32],
}

impl Path {
    fn new(review: &mean::Review, ids: &[u8; 32], tick: u32, time: f64) -> Self {
        let ranks = review.path();
        let mut w = Encoder::new();
        w.bytes(ids);
        w.u64(u64::from(tick));
        w.float(time);
        for &r in &ranks {
            let cells = review.cells(r);
            w.usize(r);
            w.usize(cells.start);
            w.usize(cells.end);
        }
        Self {
            ranks,
            stamp: mhd_io::digest(&[&w.finish()]),
        }
    }

    fn encode<const N: usize>(&self, grid: usize, link: usize, state: &[[f64; N]]) -> Vec<u8> {
        let mut w = Encoder::new();
        w.bytes(&self.stamp);
        w.usize(grid);
        w.usize(link);
        for row in state {
            w.floats(row);
        }
        seal(GAS, &w.finish())
    }

    fn decode<const N: usize>(
        &self,
        grid: usize,
        link: usize,
        count: usize,
        wire: &[u8],
    ) -> Result<Vec<[f64; N]>> {
        let mut r = Decoder::new(unseal(wire, GAS)?);
        if r.bytes()? != self.stamp || r.usize()? != grid || r.usize()? != link {
            return Err("stale moving gas prefix".into());
        }
        let state = (0..count)
            .map(|_| r.floats())
            .collect::<std::result::Result<Vec<[f64; N]>, _>>()?;
        r.finish()?;
        if !state.iter().flatten().all(|x| x.is_finite())
            || (grid != 0 && state.iter().any(|v| v[0] < 0.))
        {
            return Err("invalid moving gas accumulator".into());
        }
        Ok(state)
    }

    fn pass<const N: usize>(
        &self,
        layout: &dyn Transport,
        grid: usize,
        seed: &[[f64; N]],
        update: impl Fn(&mut [[f64; N]]) -> Result<()>,
    ) -> Result<Vec<[f64; N]>> {
        let wire = layout.ordered(&self.ranks, &self.encode(grid, 0, seed), &|i, raw| {
            let mut state = self
                .decode::<N>(grid, i, seed.len(), raw)
                .map_err(|e| e.to_string())?;
            update(&mut state).map_err(|e| e.to_string())?;
            Ok(self.encode(grid, i + 1, &state))
        })?;
        agreed(
            layout,
            self.decode(grid, self.ranks.len(), seed.len(), &wire),
        )
    }
}

impl Fold<'_> {
    pub(super) fn samples(
        &self,
        rows: &HaloRows<12>,
        range: Range<usize>,
    ) -> Result<Vec<VelocitySample3>> {
        let mesh = self.epoch.magnetic.samples().mesh();
        if range.end > mesh.cell_count() || rows.len() != range.len() {
            return Err("incomplete moving reductions".into());
        }
        let mut samples = Vec::with_capacity(rows.len());
        for (i, (&key, row)) in range.zip(rows) {
            if key != i
                || row[0] != i as f64
                || row[1] != f64::from(self.tick)
                || !row.iter().all(|x| x.is_finite())
                || row[10] <= 0.
                || row[11] <= 0.
            {
                return Err("invalid moving reduction row".into());
            }
            let c = mesh.cell_at(i);
            samples.push(VelocitySample3 {
                id: c.id,
                position: c.centroid,
                volume: c.volume,
                velocity: row[7..10].try_into().unwrap(),
            });
        }
        Ok(samples)
    }

    pub(super) fn distribute(
        &self,
        layout: &dyn Transport,
        review: &mean::Review,
        rows: &HaloRows<12>,
        ids: &[u8; 32],
        time: f64,
        team: Option<&parallel::RankTeam>,
    ) -> Result<(Conservative, Vec3, [f64; 2], SmoothVelocity3)> {
        let samples = agreed(
            layout,
            self.samples(rows, review.cells(layout.local_rank())),
        )?;
        let path = Path::new(review, ids, self.tick, time);
        let reduced = path.pass(layout, 0, &[Totals::default().words()], |state| {
            let mut t = Totals::read(&state[0])?;
            t.extend(rows, &samples);
            state[0] = t.words();
            Ok(())
        })?;
        let totals = Totals::read(&reduced[0])?;
        let (posted, bulk, minima) = totals.finish()?;
        let origin = agreed(layout, self.shifted(bulk))?;
        let lengths = self.epoch.magnetic.samples().mesh().domain().width;
        let auxiliary = path.deposit(
            layout,
            &samples,
            lengths,
            origin.position,
            totals.volume,
            team,
        )?;
        Ok((posted, bulk, minima, auxiliary))
    }
}

impl Path {
    fn deposit(
        &self,
        layout: &dyn Transport,
        samples: &[VelocitySample3],
        lengths: Vec3,
        origin: Vec3,
        volume: f64,
        team: Option<&parallel::RankTeam>,
    ) -> Result<SmoothVelocity3> {
        let sites: Vec<_> = samples.iter().collect();
        // Precompute the local weights concurrently on every rank. Each
        // handoff carries only four numbers per corner. No block rounds a
        // separate partial sum or divides by a local denominator.
        for n in [4usize, 2, 1] {
            let block = agreed(
                layout,
                work::on_team(team, || {
                    Ok(DepositBlock3::new(&sites, lengths, origin, n, volume)?)
                }),
            )?;
            let corners = self.pass(layout, n, &vec![[0.; 4]; n.pow(3)], |prefix| {
                let current = work::on_team(team, || {
                    parallel::map_indexed(prefix.len(), std::num::NonZeroUsize::MIN, |i| {
                        block.corner(i, prefix[i]).2
                    })
                });
                prefix.copy_from_slice(&current);
                Ok(())
            })?;
            if corners.iter().any(|c| c[0] == 0.) {
                continue;
            }
            let values = corners
                .iter()
                .map(|&[w, x, y, z]| [x / w, y / w, z / w])
                .collect::<Vec<_>>();
            let auxiliary = agreed(
                layout,
                SmoothVelocity3::from_deposit(lengths, origin, n, &values).map_err(Into::into),
            )?;
            return Ok(auxiliary);
        }
        Err(crate::auxiliary3::AuxiliaryError3::AuxiliaryTransitionUnresolved.into())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::three_d::{Image3, fit::SampleKey3};
    use parallel::layout::LocalLayout;

    fn point(i: usize, position: Vec3, velocity: Vec3) -> VelocitySample3 {
        VelocitySample3 {
            id: SampleKey3::from_words(17, i as u64, Image3::ZERO).owner,
            position,
            velocity,
            volume: 1.,
        }
    }

    #[test]
    fn gas_path_checks_identity_link_and_clock() -> Result<()> {
        let r = mean::Review::gas(&[2, 2, 1, 1, 0], 4, 0);
        let path = Path::new(&r, &[2; 32], 5, 0.25);
        assert_eq!(path.ranks, [2, 1, 0]);
        assert!(r.cells(3).is_empty());
        let w = path.encode(4, 1, &[[0.25, 1., 2., 3.]]);
        assert_eq!(path.decode::<4>(4, 1, 1, &w)?, [[0.25, 1., 2., 3.]]);
        assert!(path.decode::<4>(4, 2, 1, &w).is_err());
        assert!(path.decode::<4>(2, 1, 1, &w).is_err());
        assert!(path.decode::<4>(4, 1, 2, &w).is_err());
        let reverse = mean::Review::gas(&[0, 0, 1, 1, 2], 4, 0);
        for bad in [
            Path::new(&r, &[3; 32], 5, 0.25),
            Path::new(&r, &[2; 32], 6, 0.25),
            Path::new(&r, &[2; 32], 5, 0.5),
            Path::new(&reverse, &[2; 32], 5, 0.25),
        ] {
            assert!(bad.decode::<4>(4, 1, 1, &w).is_err())
        }
        for v in [-1., f64::NAN, f64::INFINITY] {
            let bad = path.encode(4, 1, &[[v, 1., 2., 3.]]);
            assert!(path.decode::<4>(4, 1, 1, &bad).is_err())
        }
        let mut corrupt = w;
        corrupt[70] ^= 1;
        assert!(path.decode::<4>(4, 1, 1, &corrupt).is_err());
        Ok(())
    }

    #[test]
    fn gas_prefix_keeps_rounding_and_posted_budget() -> Result<()> {
        let samples = [1e20, 0., -1e20, 1.].map(|v| point(0, [0.; 3], [v, 0., 0.]));
        let mut t = Totals::default();
        for start in [0, 2] {
            let mut rows = HaloRows::new();
            for (i, s) in samples.iter().enumerate().skip(start).take(2) {
                let mut row = [0.; 12];
                row[2] = 2.;
                row[3] = -s.velocity[0];
                row[10] = 1. + i as f64;
                row[11] = 5. - i as f64;
                rows.insert(i, row);
            }
            t.extend(&rows, &samples[start..start + 2]);
            t = Totals::read(&t.words())?;
        }
        let (posted, bulk, minima) = t.finish()?;
        assert_eq!(posted, [8., -1., 0., 0., 0.]);
        assert_eq!(bulk, [0.25, 0., 0.]);
        assert_eq!(minima, [1., 2.]);
        Ok(())
    }

    #[test]
    fn ordered_deposit_matches_serial_including_coarse_retry() -> Result<()> {
        let layout = LocalLayout(std::num::NonZeroUsize::MIN);
        let path = Path::new(&mean::Review::gas(&[0], 1, 0), &[1; 32], 1, 1.);
        let sites = [point(0, [0.; 3], [3., -4., 0.5])];
        let serial = SmoothVelocity3::deposit([1.; 3], [0.; 3], &sites, 4)?;
        let local = path.deposit(&layout, &sites, [1.; 3], [0.; 3], 1., None)?;
        assert_eq!(local.intervals(), 2);
        assert!(local.values().eq(serial.values()));

        let samples: Vec<_> = [1e20, 0., -1e20, 1.]
            .into_iter()
            .enumerate()
            .map(|(i, x)| point(i, [0.125; 3], [x, -x, 1.]))
            .collect();
        let refs = samples.iter().collect::<Vec<_>>();
        let left = DepositBlock3::new(&refs[..2], [1.; 3], [0.; 3], 4, 4.)?;
        let right = DepositBlock3::new(&refs[2..], [1.; 3], [0.; 3], 4, 4.)?;
        let full = SmoothVelocity3::deposit([1.; 3], [0.; 3], &samples, 4)?;
        assert_eq!(full.intervals(), 4);
        for (i, exact) in full.values().enumerate() {
            let first = left.corner(i, [0.; 4]).2;
            let [w, x, y, z] = right.corner(i, first).2;
            assert_eq!(w, full.attempts[0].normalizers[i]);
            assert_eq!([x / w, y / w, z / w], exact);
        }
        Ok(())
    }
}
