//! Deposit gas in geometry order before the particle rows. Sum each stencil
//! on its target rank only after all three inverse transforms have finished.
use super::{exchange::Route, *};
use std::collections::HashMap;

impl Cut {
    fn z_node(&self, n: usize) -> Result<(usize, usize)> {
        let area = self.n * self.n;
        let &(rank, z) = self
            .address
            .get(n / area)
            .ok_or("invalid PM deposit node")?;
        Ok((rank, z * area + n % area))
    }

    fn x_node(&self, node: usize) -> Result<(usize, usize)> {
        if node >= self.n * self.n * self.n {
            return Err("invalid PM target node".into());
        }
        let (rank, x) = self.address[node % self.n];
        let (y, z) = (node / self.n % self.n, node / self.n / self.n);
        Ok((rank, (x * self.n + z) * self.n + y))
    }
}

impl Sources<'_> {
    fn shifted(&self, i: usize) -> Option<&interlace::Corners> {
        self.transfer.pair.as_ref().map(|pair| &pair.points[i])
    }

    pub(super) fn deposit<L: Reductions>(
        &self,
        route: &Route<'_, L>,
        cut: &Cut,
    ) -> Result<Vec<Complex64>> {
        let mut mass = joined(
            route.layout,
            allocate(cut.len(), Complex64::default()).map_err(|e| e.to_string()),
        )?;
        for (stage, rows) in [(0, self.gas), (1, self.points.as_slice())] {
            if stage == 0 && self.volume.is_none() {
                continue;
            }
            let out = joined(
                route.layout,
                (|| {
                    let mut out = route.writers();
                    let mut emit = |stencil: &[Entry], m: f64, part: usize| -> Result<()> {
                        for &(node, w) in stencil {
                            let (owner, local) = cut.z_node(node)?;
                            let v = m * w;
                            if !v.is_finite() {
                                return Err("nonfinite PM contribution".into());
                            }
                            out[owner].usize(2 * local + part);
                            out[owner].float(v);
                        }
                        Ok(())
                    };
                    for (i, &(r, m)) in rows.iter().enumerate() {
                        if let Some(s) = if stage == 1 { self.shifted(i) } else { None } {
                            emit(r, 0.5 * m, 0)?;
                            emit(s, 0.5 * m, 1)?;
                        } else {
                            emit(r, m, 0)?;
                        }
                    }
                    Ok(out)
                })(),
            )?;
            let packets = route.send(stage, out)?;
            joined(
                route.layout,
                (|| {
                    for packet in packets {
                        if packet.len() % 16 != 0 {
                            return Err("invalid PM deposit width".into());
                        }
                        let mut r = Decoder::new(&packet);
                        for _ in 0..packet.len() / 16 {
                            let tag = r.usize()?;
                            let m = mass.get_mut(tag / 2).ok_or("nonlocal PM contribution")?;
                            let dst = if tag % 2 == 0 { &mut m.re } else { &mut m.im };
                            *dst += r.float()?;
                            if !dst.is_finite() {
                                return Err("nonfinite deposited PM mass".into());
                            }
                        }
                        r.finish()?;
                    }
                    Ok(())
                })(),
            )?;
        }
        Ok(mass)
    }

    fn targets(&self) -> impl Iterator<Item = usize> + '_ {
        let shifted = self
            .transfer
            .pair
            .iter()
            .flat_map(|p| p.points.iter().map(|s| s.as_slice()));
        self.gas
            .iter()
            .chain(&self.points)
            .map(|(r, _)| *r)
            .chain(shifted)
            .flat_map(|row| row.iter().map(|&(j, _)| j))
    }

    pub(super) fn sample<L: Reductions, const D: usize>(
        &self,
        route: &Route<'_, L>,
        cut: &Cut,
        grid: &[Vec<Complex64>; D],
    ) -> Result<(Vec<[f64; D]>, usize)> {
        let paired = self.transfer.pair.is_some();
        let mut order = vec![Vec::new(); cut.planes.len()];
        let mut sampled = HashMap::<usize, [Complex64; D]>::new();
        let out = joined(
            route.layout,
            (|| {
                let mut out = route.writers();
                for node in self.targets() {
                    if let std::collections::hash_map::Entry::Vacant(slot) = sampled.entry(node) {
                        let (owner, local) = cut.x_node(node)?;
                        out[owner].usize(local);
                        order[owner].push(node);
                        slot.insert([Complex64::default(); D]);
                    }
                }
                Ok(out)
            })(),
        )?;
        let requests = route.send(7, out)?;
        let reply = joined(
            route.layout,
            (|| {
                let mut reply = route.writers();
                for (p, w) in requests.iter().zip(&mut reply) {
                    if p.len() % 8 != 0 {
                        return Err("invalid PM request width".into());
                    }
                    let mut r = Decoder::new(p);
                    for _ in 0..p.len() / 8 {
                        let j = r.usize()?;
                        for a in grid {
                            let v = a.get(j).ok_or("invalid PM field request")?;
                            w.float(v.re);
                            if paired {
                                w.float(v.im);
                            }
                        }
                    }
                    r.finish()?;
                }
                Ok(reply)
            })(),
        )?;
        drop(requests);
        let replies = route.send(8, reply)?;
        joined(
            route.layout,
            (|| {
                for (p, ids) in replies.iter().zip(&order) {
                    let mut r = Decoder::new(p);
                    for node in ids {
                        let values = sampled.get_mut(node).ok_or("unexpected PM field")?;
                        for v in values {
                            v.re = r.float()?;
                            if paired {
                                v.im = r.float()?;
                            }
                        }
                    }
                    r.finish()?;
                }
                Ok(())
            })(),
        )?;
        drop(replies);
        let gather = |row: &[Entry], shift: Option<&interlace::Corners>| {
            std::array::from_fn(|d| {
                let base = row.iter().map(|&(j, w)| w * sampled[&j][d].re).sum::<f64>();
                if let Some(other) = shift {
                    let b = other
                        .iter()
                        .map(|&(j, w)| w * sampled[&j][d].im)
                        .sum::<f64>();
                    0.5 * (base + b)
                } else {
                    base
                }
            })
        };
        let result = route.layout.with_local_team(|| {
            mhd_parallel::map(self.gas.len() + self.points.len(), |i| {
                if let Some((r, _)) = self.gas.get(i) {
                    gather(r, None)
                } else {
                    let j = i - self.gas.len();
                    gather(self.points[j].0, self.shifted(j))
                }
            })
        });
        joined(
            route.layout,
            result.and_then(|rows: Vec<[f64; D]>| {
                if rows.iter().flatten().all(|v| v.is_finite()) {
                    Ok((rows, sampled.len()))
                } else {
                    Err("nonfinite distributed PM force".into())
                }
            }),
        )
    }
}
