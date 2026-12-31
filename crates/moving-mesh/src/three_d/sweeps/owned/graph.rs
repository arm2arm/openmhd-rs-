//! Owner CSR. Slots below diagonal.len() are owned, followed by distinct
//! ghosts in (rank, ID) order. Face order is the canonical key order.
use super::*;
use std::collections::BTreeSet;

struct Link {
    send: Vec<usize>,
    receive: usize,
    publish: Vec<usize>,
    accept: Vec<usize>,
}

struct Entry {
    column: usize,
    weight: f64,
}

pub(super) struct Graph<'a> {
    team: &'a Team,
    ends: Vec<usize>,
    entries: Vec<Entry>,
    pairs: Vec<[usize; 2]>,
    links: Vec<Link>,
    anchor: Option<usize>,
    pub(super) diagonal: Vec<f64>,
    pub(super) norm: f64,
}

impl<'a> Graph<'a> {
    pub(super) fn new(
        team: &'a Team,
        dir: &Directory,
        cells: &[Volume],
        faces: &[Contact],
    ) -> Result<Self> {
        let rank = team.peers.rank();
        let size = team.peers.size();
        let n = cells.len();
        let index = |id| cells.binary_search_by_key(&id, |c| c.id).ok();
        let anchor = index(dir.ranges[0].0);
        let mut send = vec![BTreeSet::new(); size];
        let mut ghosts = BTreeSet::new();
        let mut links: Vec<_> = (0..size)
            .map(|_| Link {
                send: vec![],
                receive: 0,
                publish: vec![],
                accept: vec![],
            })
            .collect();
        let mut out = vec![vec![]; size];
        let mut prepare = || {
            let mut last = None;
            for (j, f) in faces.iter().enumerate() {
                let FaceKey3::Interior { lo, hi, .. } = f.key else {
                    return None;
                };
                if lo >= hi
                    || !f.raw.is_finite()
                    || !(f.weight > 0. && f.weight.is_finite())
                    || last.is_some_and(|k| k >= f.key)
                {
                    return None;
                }
                last = Some(f.key);
                let a = dir.owner(lo)?;
                let b = dir.owner(hi)?;
                if a == rank && b == rank {
                    index(lo)?;
                    index(hi)?;
                    continue;
                }
                let (r, own, other) = if a == rank {
                    links[b].publish.push(j);
                    (b, lo, hi)
                } else if b == rank {
                    links[a].accept.push(j);
                    (a, hi, lo)
                } else {
                    return None;
                };
                send[r].insert(index(own)?);
                if ghosts.insert((r, other)) {
                    links[r].receive += 1;
                }
                out[r].extend(key_words(f.key)?);
                out[r].extend([f.raw, f.weight]);
            }
            // Refuse the full-vector case before any value exchange.
            (n + ghosts.len() < dir.count).then_some(())
        };
        team.vote(prepare())?;
        // Never post receives based on unilateral counts. Compare both
        // sorted lists including image and exact endpoint quadrature bits.
        let incoming = team.exchange(out.clone(), None)?;
        let matched = incoming.iter().zip(&out).all(|(a, b)| {
            a.iter()
                .map(|x| x.to_bits())
                .eq(b.iter().map(|x| x.to_bits()))
        });
        team.vote(matched.then_some(()))?;
        drop(out);
        drop(incoming);
        for (link, slots) in links.iter_mut().zip(send) {
            link.send = slots.into_iter().collect();
        }
        let ghost: Vec<_> = ghosts.into_iter().collect();
        let slot = |id| {
            index(id).unwrap_or_else(|| {
                n + ghost
                    .binary_search_by_key(&id, |&(_, key)| key)
                    .expect("checked remote ID")
            })
        };
        let pairs: Vec<_> = faces
            .iter()
            .map(|f| {
                let FaceKey3::Interior { lo, hi, .. } = f.key else {
                    unreachable!()
                };
                [slot(lo), slot(hi)]
            })
            .collect();
        let mut ends = vec![0; n + 1];
        for &i in pairs.iter().flatten().filter(|&&i| i < n) {
            ends[i + 1] += 1;
        }
        for i in 0..n {
            ends[i + 1] += ends[i];
        }
        let mut next = ends.clone();
        let mut entries: Vec<_> = (0..ends[n])
            .map(|_| Entry {
                column: 0,
                weight: 0.,
            })
            .collect();
        for (&[a, b], f) in pairs.iter().zip(faces) {
            for (i, column) in [(a, b), (b, a)] {
                if i < n {
                    entries[next[i]] = Entry {
                        column,
                        weight: f.weight,
                    };
                    next[i] += 1;
                }
            }
        }
        let mut graph = Self {
            team,
            ends,
            entries,
            pairs,
            links,
            anchor,
            diagonal: vec![0.; n],
            norm: 0.,
        };
        graph.check_connected()?;
        let ground = if rank == dir.ranges[0].2 {
            anchor
        } else {
            ghost
                .binary_search_by_key(&dir.ranges[0].0, |&(_, key)| key)
                .ok()
                .map(|i| n + i)
        };
        let mut norm = 0_f64;
        for i in 0..n {
            if Some(i) == anchor {
                graph.diagonal[i] = 1.;
                continue;
            }
            let mut d = 0.;
            let mut off = 0.;
            for e in graph.row(i) {
                d += e.weight;
                if Some(e.column) != ground {
                    off += e.weight;
                }
            }
            norm = norm.max(d + off);
            graph.diagonal[i] = d;
        }
        graph.norm = team.layout.maxima([norm])[0];
        if !graph.norm.is_finite() {
            return Err(SweepError3::NonFinite);
        }
        Ok(graph)
    }

    fn row(&self, i: usize) -> &[Entry] {
        &self.entries[self.ends[i]..self.ends[i + 1]]
    }

    // Flood each local component before crossing a rank boundary. This
    // also checks connectivity on a stationary step with zero RHS.
    fn check_connected(&self) -> Result<()> {
        let n = self.diagonal.len();
        let mut reached = vec![0.; n];
        let mut pending = Vec::new();
        if let Some(i) = self.anchor {
            reached[i] = 1.;
            pending.push(i);
        }
        loop {
            let changed = !pending.is_empty();
            while let Some(i) = pending.pop() {
                for e in self.row(i) {
                    if e.column < n && reached[e.column] == 0. {
                        reached[e.column] = 1.;
                        pending.push(e.column);
                    }
                }
            }
            let [missing, progress] = self
                .team
                .layout
                .maxima([f64::from(reached.contains(&0.)), f64::from(changed)]);
            if missing == 0. {
                return Ok(());
            }
            if progress == 0. {
                return Err(SweepError3::SingularGraph);
            }
            let halo = self.halo(&reached)?;
            for (i, known) in reached.iter_mut().enumerate() {
                if *known == 0.
                    && self
                        .row(i)
                        .iter()
                        .any(|e| e.column >= n && halo[e.column] != 0.)
                {
                    *known = 1.;
                    pending.push(i);
                }
            }
        }
    }

    pub(super) fn stats(&self) -> SweepStats3 {
        let rows = self.diagonal.len();
        let ghosts: usize = self.links.iter().map(|l| l.receive).sum();
        let routes: usize = self
            .links
            .iter()
            .map(|l| l.send.capacity() + l.publish.capacity() + l.accept.capacity())
            .sum();
        let graph_bytes = (routes + self.ends.capacity()) * size_of::<usize>()
            + self.links.capacity() * size_of::<Link>()
            + self.entries.capacity() * size_of::<Entry>()
            + self.pairs.capacity() * size_of::<[usize; 2]>()
            + self.diagonal.capacity() * 8;
        SweepStats3 {
            rows,
            ghosts,
            graph_bytes,
            entries: self.entries.len(),
            produced_edges: self.pairs.iter().filter(|p| p[0] < rows).count(),
            // RHS, r, x, direction, product and the product's halo.
            peak_vector_bytes: (6 * rows + ghosts) * 8,
            ..Default::default()
        }
    }

    pub(super) fn incidences(&self) -> impl Iterator<Item = (usize, usize, f64)> + '_ {
        let n = self.diagonal.len();
        self.pairs.iter().enumerate().flat_map(move |(j, &[a, b])| {
            [(a, j, 1.), (b, j, -1.)]
                .into_iter()
                .filter(move |&(i, _, _)| i < n)
        })
    }

    fn halo(&self, x: &[f64]) -> Result<Vec<f64>> {
        let out = self
            .links
            .iter()
            .map(|l| l.send.iter().map(|&i| x[i]).collect())
            .collect();
        let counts: Vec<_> = self.links.iter().map(|l| l.receive).collect();
        let incoming = self.team.exchange(out, Some(&counts))?;
        let mut values = Vec::with_capacity(x.len() + counts.iter().sum::<usize>());
        values.extend_from_slice(x);
        values.extend(incoming.into_iter().flatten());
        Ok(values)
    }

    pub(super) fn correct(&self, faces: &[Contact], x: &[f64], delta: &mut [f64]) -> Result<()> {
        let values = self.halo(x)?;
        for (j, &[a, b]) in self.pairs.iter().enumerate() {
            if a < x.len() {
                delta[j] += faces[j].weight * (values[a] - values[b]);
            }
        }
        let out = self
            .links
            .iter()
            .map(|l| l.publish.iter().map(|&j| delta[j]).collect())
            .collect();
        let counts: Vec<_> = self.links.iter().map(|l| l.accept.len()).collect();
        let incoming = self.team.exchange(out, Some(&counts))?;
        for (l, msg) in self.links.iter().zip(incoming) {
            for (&j, v) in l.accept.iter().zip(msg) {
                delta[j] = v;
            }
        }
        self.team
            .vote(delta.iter().all(|v| v.is_finite()).then_some(()))
    }
}

impl sparse::Matrix for Graph<'_> {
    fn reduce(&self, products: impl Iterator<Item = f64>) -> Result<f64> {
        exact::sum(&self.team.layout, products)
    }
    fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N] {
        self.team.layout.maxima(local)
    }
    fn apply(&self, x: &[f64], out: &mut [f64]) -> Result<()> {
        let values = self.halo(x)?;
        let (ends, entries, anchor) = (&self.ends, &self.entries, self.anchor);
        mhd_parallel::fill_indexed(out, std::num::NonZeroUsize::new(1024).unwrap(), |i| {
            if Some(i) == anchor {
                return 0.;
            }
            entries[ends[i]..ends[i + 1]]
                .iter()
                .fold(0., |sum, e| sum + e.weight * (x[i] - values[e.column]))
        });
        Ok(())
    }
}
