//! Candidate sites for a trial exact radius R. Every owned vertex is checked
//! against R after clipping. No occupancy assumption on this partial index.
use super::*;

pub(super) struct Patch {
    pub cloud: IndexedPeriodicFaces3,
    pub global: Vec<usize>,
    pub owners: Vec<usize>,
    pub own: Range<usize>,
    pub send: Vec<Vec<usize>>,
    pub receive: Vec<Range<usize>>,
}

impl Patch {
    pub fn slot(&self, global: usize) -> Wire<usize> {
        self.global
            .binary_search(&global)
            .map_err(|_| format!("missing ghost ordinal {global}"))
    }
    pub fn ordinal(&self, slot: u32) -> u32 {
        self.global[slot as usize] as u32
    }

    pub fn request(
        team: &Team,
        local: &[Generator3],
        radius: f64,
        stats: &mut OwnedGeometryStats3,
    ) -> Wire<Self> {
        let reach = 2. * radius;
        let send = team.send_to(local, reach);
        // Gate on counts before sending coordinates, even on a discarded trial.
        let counts = team
            .peers
            .lengths(&send.iter().map(Vec::len).collect::<Vec<_>>());
        let counts = team.agree("candidate counts", counts)?;
        let mut receive = Vec::new();
        let mut n = 0usize;
        let mut check = || -> Wire<()> {
            if counts.len() != team.ranges.len() || counts[team.rank] != 0 {
                return Err("invalid count exchange".into());
            }
            for (r, &count) in counts.iter().enumerate() {
                if count > team.ranges[r].len() {
                    return Err("excess ghost count".into());
                }
                let rows = if r == team.rank { local.len() } else { count };
                receive.push(n..n + rows);
                n += rows;
            }
            if n >= team.total {
                return Err(format!(
                    "uncertified layout: halo would require all {n} sites"
                ));
            }
            Ok(())
        };
        team.agree("halo capacity", check())?;
        stats.peak_sites = stats.peak_sites.max(n);
        let mut out = encoders(team);
        for (e, rows) in out.iter_mut().zip(&send) {
            for &i in rows {
                e.usize(team.ranges[team.rank].start + i);
                write_site(e, &local[i]);
            }
        }
        let mut global = Vec::with_capacity(n);
        let mut sites = Vec::with_capacity(n);
        let mut owners = Vec::with_capacity(n);
        team.exchange(SITES, stats, out, |src, d, _| {
            for (i, _) in receive[src].clone().enumerate() {
                let (j, g) = if src == team.rank {
                    (team.ranges[src].start + i, local[i])
                } else {
                    (d.usize()?, read_site(d)?)
                };
                if !team.ranges[src].contains(&j) || global.last().is_some_and(|&last| last >= j) {
                    return Err("duplicate or misrouted site".into());
                }
                global.push(j);
                sites.push(g);
                owners.push(src);
            }
            Ok(())
        })?;
        let cloud = team.agree("local index", text(index(team.domain, sites, radius)))?;
        let bins = &cloud.bins;
        let storage = sites_bytes(&cloud)
            + global.capacity() * size_of::<usize>()
            + owners.capacity() * size_of::<usize>()
            + send
                .iter()
                .map(|v| v.capacity() * size_of::<usize>())
                .sum::<usize>()
            + bins.owners.capacity() * size_of::<Vec<usize>>()
            + bins
                .owners
                .iter()
                .map(|v| v.capacity() * size_of::<usize>())
                .sum::<usize>();
        stats.peak_index_bytes = stats.peak_index_bytes.max(storage);
        Ok(Self {
            cloud,
            global,
            owners,
            own: receive[team.rank].clone(),
            send,
            receive,
        })
    }

    pub fn measures(
        &self,
        team: &Team,
        stats: &mut OwnedGeometryStats3,
        owned: Vec<CellGeometry3>,
    ) -> Wire<Vec<CellGeometry3>> {
        let mut out = encoders(team);
        let mut encode = || -> Wire<()> {
            for (e, rows) in out.iter_mut().zip(&self.send) {
                for &i in rows {
                    let c = &owned[i];
                    e.usize(team.ranges[team.rank].start + i);
                    e.float(c.volume);
                    e.floats(&c.centroid_offset);
                    write_tensor(e, &text(c.central_second_moment())?);
                    e.float(c.surface_area);
                    e.float(c.bounding_radius);
                    e.float(c.minimum_generator_face_distance);
                }
            }
            Ok(())
        };
        team.agree("outgoing measures", encode())?;
        let mut cells = Vec::with_capacity(self.global.len());
        let mut local = owned.into_iter();
        team.exchange(METRICS, stats, out, |src, d, _| {
            if src == team.rank {
                cells.extend(&mut local);
                return Ok(());
            }
            for i in self.receive[src].clone() {
                if d.usize()? != self.global[i] {
                    return Err("missing or stale ghost measure".into());
                }
                cells.push(CellGeometry3 {
                    generator: self.cloud.sites[i],
                    volume: d.float()?,
                    centroid_offset: d.floats()?,
                    central_second_moment: Some(Box::new(read_tensor(d)?)),
                    surface_area: d.float()?,
                    bounding_radius: d.float()?,
                    minimum_generator_face_distance: d.float()?,
                    incidences: Vec::new(),
                });
            }
            Ok(())
        })?;
        stats.peak_measures = stats.peak_measures.max(cells.len());
        Ok(cells)
    }
}

fn sites_bytes(cloud: &IndexedPeriodicFaces3) -> usize {
    let b = &cloud.bins;
    cloud.sites.capacity() * size_of::<Generator3>()
        + b.addresses.capacity() * size_of::<[i64; 3]>()
        + b.points.capacity() * size_of::<[D; 3]>()
        + b.offsets.capacity() * size_of::<[i64; 3]>()
}

fn index(domain: Domain3, sites: Vec<Generator3>, radius: f64) -> Result<IndexedPeriodicFaces3> {
    let width = domain.width.map(D::from_f64);
    let mut size = 1i64;
    while (2 * size).pow(3) <= sites.len() as i64 {
        size *= 2
    }
    let grid = [
        edges(domain.anchor[0], &width[0], size)?,
        edges(domain.anchor[1], &width[1], size)?,
        edges(domain.anchor[2], &width[2], size)?,
    ];
    let mut owners = vec![Vec::new(); size.pow(3) as usize];
    let mut points = Vec::with_capacity(sites.len());
    let mut addresses = Vec::with_capacity(sites.len());
    for (i, g) in sites.iter().enumerate() {
        let p = g.position.map(D::from_f64);
        let a = [
            interval(&grid[0], &p[0])? as i64,
            interval(&grid[1], &p[1])? as i64,
            interval(&grid[2], &p[2])? as i64,
        ];
        owners[flatten(a, size)].push(i);
        points.push(p);
        addresses.push(a);
    }
    let r = D::from_f64(radius);
    let radius_squared = r.mul(&r)?;
    let twice_radius_squared = radius_squared.add(&radius_squared)?;
    let limit = twice_radius_squared.add(&twice_radius_squared)?;
    let offsets = candidate_offsets(size, &width, &limit, MAX_CANDIDATE_IMAGES)?;
    let bins = PeriodicBins {
        order: None,
        size,
        owners,
        points,
        addresses,
        offsets,
        radius_squared,
        twice_radius_squared,
    };
    Ok(IndexedPeriodicFaces3 {
        sites,
        domain,
        width,
        length: domain.width.into_iter().fold(0., f64::max),
        bins,
    })
}
