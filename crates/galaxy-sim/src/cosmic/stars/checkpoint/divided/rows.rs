//! Gas and dark owners can read their final ranges directly. Stars are
//! contiguous by old owner on disk, then handed to their new cyclic owners.
use super::{
    BAD, Conserved, Dark, Error, Input, Layout, Output, Peers, Star, State, StellarSources,
    Universe, bounds, range, together,
};
use galaxy_types::{CellId, EntityId, ParticleId};
use mhd_parallel::peers::exchange_sized;
use std::fs::File;

fn inside(position: [f64; 3], width: f64) -> bool {
    position.iter().all(|&x| (0.0..width).contains(&x))
}

fn cell(input: &mut Input<'_>, width: f64) -> Result<([f64; 3], Conserved, f64, f64), Error> {
    let site = input.get()?;
    let [mass, energy, expected, volume] = input.get()?;
    let q = Conserved {
        mass,
        energy,
        momentum: input.get()?,
        tracers: input.get()?,
    };
    if !(inside(site, width)
        && mass > 0.
        && q.thermal() > 0.
        && volume > 0.
        && expected >= 0.
        && (0.0..=mass).contains(&q.tracers[0])
        && (0.0..=mass).contains(&q.tracers[1]))
    {
        return Err(BAD);
    }
    Ok((site, q, expected, volume))
}

fn particle(input: &mut Input<'_>, width: f64) -> Result<Dark, Error> {
    let [mass] = input.get()?;
    let p = Dark {
        mass,
        position: input.get()?,
        velocity: input.get()?,
    };
    if !(mass > 0. && inside(p.position, width)) {
        return Err(BAD);
    }
    Ok(p)
}

struct Births {
    cells: usize,
    first: usize,
    count: usize,
    width: f64,
    steps: u64,
    start: f64,
    a: f64,
    seconds: f64,
}

impl Births {
    fn parse(&self, input: &mut Input<'_>) -> Result<(usize, Star), Error> {
        let id = input.number()?;
        let n = usize::try_from(id)
            .map_err(|_| BAD)?
            .checked_sub(self.first)
            .ok_or(BAD)?;
        let parent = input.number()?;
        let step = input.number()?;
        let [birth_a, birth_seconds, mass, metals, thermal] = input.get()?;
        let position = input.get()?;
        let velocity = input.get()?;
        if !(n < self.count
            && parent < self.cells as u64
            && step > 0
            && step <= self.steps
            && self.start < birth_a
            && birth_a <= self.a
            && birth_seconds > 0.
            && birth_seconds <= self.seconds
            && mass > 0.
            && (0.0..=mass).contains(&metals)
            && thermal >= 0.
            && inside(position, self.width))
        {
            return Err(BAD);
        }
        Ok((
            n,
            Star {
                id: ParticleId::new(EntityId::new(0, id)),
                parent: CellId::new(EntityId::new(0, parent)),
                step,
                birth_a,
                birth_seconds,
                mass,
                metals,
                thermal,
                position,
                velocity,
            },
        ))
    }
}

impl Layout {
    pub(super) fn write_rows(
        &self,
        file: &mut File,
        key: &[u8],
        run: &Universe,
        s: &StellarSources,
        rank: usize,
        size: usize,
    ) -> Result<(), Error> {
        let gas = &run.gas;
        let width = gas.domain.width[0];
        let own = gas.own();
        let indices = self.gas.part(rank);
        if own.len() != indices.len() {
            return Err(BAD);
        }
        self.gas.write(file, rank, key, |out, j| {
            let at = out.0.len();
            let i = own.start + j;
            if gas.name(i) != indices.start + j {
                return Err(BAD);
            }
            let q = &gas.cells[i];
            out.put(&gas.sites[i]);
            out.put(&[
                q.mass,
                q.energy,
                s.expected_by_cell[j],
                gas.mesh.shapes[i].volume,
            ]);
            out.put(&q.momentum);
            out.put(&q.tracers);
            cell(&mut Input(&out.0[at..]), width)?;
            if let Some(wind) = &s.wind {
                let pending = wind.credits_j[j];
                if !pending.is_finite() || pending < 0. {
                    return Err(BAD);
                }
                out.put(&[pending]);
            }
            Ok(())
        })?;
        if let Some(table) = &self.field {
            let field = run.carried().ok_or(BAD)?;
            let heat = field.heat.as_ref().ok_or(BAD)?;
            table.write(file, rank, key, |out, j| {
                let i = own.start + j;
                let [x, y, z] = field.potential[i];
                let row = [x, y, z, heat.energy[i]];
                if row[3] < 0. || !row.iter().all(|v| v.is_finite()) {
                    return Err(BAD);
                }
                out.put(&row);
                Ok(())
            })?;
        }
        self.dark.write(file, rank, key, |out, i| {
            let at = out.0.len();
            let p = &run.dark[i];
            out.put(&[p.mass]);
            out.put(&p.position);
            out.put(&p.velocity);
            particle(&mut Input(&out.0[at..]), width)?;
            Ok(())
        })?;
        let births = Births {
            cells: gas.count(),
            first: gas.count() + run.particles(),
            count: s.star_count(),
            width,
            steps: run.steps,
            start: s.start_a,
            a: run.a,
            seconds: s.total.seconds,
        };
        self.stars.write(file, rank, key, |out, j| {
            let at = out.0.len();
            let p = &s.stars[j];
            out.number(p.id.entity().counter());
            out.number(p.parent.entity().counter());
            out.number(p.step);
            out.put(&[p.birth_a, p.birth_seconds, p.mass, p.metals, p.thermal]);
            out.put(&p.position);
            out.put(&p.velocity);
            let (n, parsed) = births.parse(&mut Input(&out.0[at..]))?;
            if n != rank + j * size || parsed != *p {
                return Err(BAD);
            }
            Ok(())
        })
    }

    pub(super) fn read_rows(
        &self,
        file: &mut File,
        key: &[u8],
        state: &mut State,
        peers: &dyn Peers,
    ) -> Result<Rows, Error> {
        let (rank, size) = (peers.rank(), peers.size());
        let [cells, dark, stars] = state.counts;
        if dark.checked_mul(size).is_none() || stars.checked_mul(size).is_none() {
            return Err(BAD);
        }
        let bounds = bounds(cells, size);
        let mut rows = Rows {
            out: vec![Vec::new(); size],
            ..Rows::default()
        };
        self.gas
            .read(file, bounds[rank]..bounds[rank + 1], key, |_, _, bytes| {
                let mut input = Input(bytes);
                let (site, q, locked, volume) = cell(&mut input, state.width)?;
                if let Some(wind) = &mut state.sources.wind {
                    let [credit] = input.get()?;
                    if credit < 0. {
                        return Err(BAD);
                    }
                    wind.credits_j.push(credit);
                }
                if !input.0.is_empty() {
                    return Err(BAD);
                }
                rows.sites.push(site);
                rows.gas.push(q);
                rows.volumes.push(volume);
                state.sources.expected_by_cell.push(locked);
                Ok(())
            })?;
        if let Some(table) = &self.field {
            table.read(file, bounds[rank]..bounds[rank + 1], key, |_, _, bytes| {
                let row: [f64; 4] = Input(bytes).get()?;
                if row[3] < 0. {
                    return Err(BAD);
                }
                rows.field.push(row);
                Ok(())
            })?;
        }
        self.dark
            .read(file, range(rank, size, dark), key, |_, _, bytes| {
                rows.dark.push(particle(&mut Input(bytes), state.width)?);
                Ok(())
            })?;
        // Keep all local stars for the same layout. Otherwise stripe the
        // physical records over the readers and send each migrated star once.
        let slice = if size == state.writers {
            self.stars.part(rank)
        } else {
            range(rank, size, stars)
        };
        let births = state.births();
        self.stars.read(file, slice, key, |writer, j, bytes| {
            let (n, p) = births.parse(&mut Input(bytes))?;
            if n != writer + j * state.writers {
                return Err(BAD);
            }
            let owner = n % size;
            if owner == rank {
                rows.local.push(p);
            } else {
                // Transport the exact 14 words, including integer IDs and time.
                rows.out[owner].extend(
                    bytes
                        .as_chunks::<8>()
                        .0
                        .iter()
                        .map(|b| f64::from_le_bytes(*b)),
                );
            }
            Ok(())
        })?;
        Ok(rows)
    }
}

impl State {
    fn births(&self) -> Births {
        let [cells, dark, count] = self.counts;
        Births {
            cells,
            first: cells + dark,
            count,
            width: self.width,
            steps: self.steps,
            start: self.sources.start_a,
            a: self.a,
            seconds: self.sources.total.seconds,
        }
    }
}

#[derive(Default)]
pub(super) struct Rows {
    pub sites: Vec<[f64; 3]>,
    pub gas: Vec<Conserved>,
    pub volumes: Vec<f64>,
    pub field: Vec<[f64; 4]>,
    pub dark: Vec<Dark>,
    local: Vec<Star>,
    out: Vec<Vec<f64>>,
}

impl Rows {
    pub(super) fn distribute_stars(
        &mut self,
        state: &State,
        peers: &dyn Peers,
    ) -> Result<Vec<Star>, Error> {
        let (rank, size) = (peers.rank(), peers.size());
        let mut stars = std::mem::take(&mut self.local);
        let births = state.births();
        let receive = || -> Result<Vec<Star>, Error> {
            if state.writers != size && births.count > 0 {
                let incoming =
                    exchange_sized(peers, std::mem::take(&mut self.out)).map_err(Error::Gravity)?;
                let mut raw = Output(Vec::with_capacity(14 * 8));
                for words in incoming {
                    let (records, tail) = words.as_chunks::<14>();
                    if !tail.is_empty() {
                        return Err(BAD);
                    }
                    for row in records {
                        raw.0.clear();
                        raw.put(row);
                        let (_, p) = births.parse(&mut Input(&raw.0))?;
                        stars.push(p);
                    }
                }
                stars.sort_unstable_by_key(|s| s.id.entity().counter());
            }
            if stars.len() != births.count.saturating_sub(rank).div_ceil(size)
                || stars.iter().enumerate().any(|(i, s)| {
                    s.id.entity().counter() != (births.first + i * size + rank) as u64
                })
            {
                return Err(BAD);
            }
            Ok(stars)
        };
        together(receive())
    }
}
