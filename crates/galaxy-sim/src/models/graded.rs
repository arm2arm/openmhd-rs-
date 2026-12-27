//! Proposed frame-zero fill around a single isolated xy disc.
//! The temporary cubes only propose points. Every accepted point becomes a
//! real site of the same closed-box Voronoi mesh as the supplied gas.

use super::{Body, Gas, GasError, Matter, Random, assemble_with};
use crate::{
    search::{Parts, Search, apart},
    vector::{Vec3, dot, sub},
    voronoi::{Domain, MeshError},
};
use std::collections::HashMap;

const NEIGHBOURS: usize = 12;
const GROWTH: f64 = 0.18;
const CLEARANCE: f64 = 1.15;
const MAX_LEVEL: u32 = 20;
const MAX_CUBES: usize = 8_000_000;
const MAX_ATMOSPHERE: usize = 999_999;

#[cfg(test)]
mod readiness;

/// Construction failures leave the caller without a partial mesh.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GradedError {
    InvalidInput(&'static str),
    /// The disc requests a spacing smaller than width / 2^20.
    TooFine(usize),
    /// Reached the work or site budget before covering the box.
    Limit(&'static str, usize),
    Gas(GasError),
}

impl From<GasError> for GradedError {
    fn from(error: GasError) -> Self {
        Self::Gas(error)
    }
}

impl std::fmt::Display for GradedError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::InvalidInput(reason) => write!(f, "invalid graded disc: {reason}"),
            Self::TooFine(i) => write!(f, "disc site {i} requires spacing below width / 2^20"),
            Self::Limit(kind, limit) => write!(f, "graded atmosphere exceeds {limit} {kind}"),
            Self::Gas(error) => error.fmt(f),
        }
    }
}

impl std::error::Error for GradedError {}

/// Assemble one isolated disc for a time-zero geometry experiment.
///
/// Supply the original disc or its replacement in the same centred, xy chart
/// (kpc), with at least thirteen distinct gas sites. The loose surrounding
/// points are ignored. Disc and body order and the physical ambient density
/// and specific thermal energy follow [super::assemble]. No evolution, magnetic
/// initialization or support acceptance is performed here.
pub fn assemble_graded(
    mut galaxy: Matter,
    width: f64,
    thin: f64,
    heat: f64,
) -> Result<(Gas, Vec<Body>), GradedError> {
    if ![width, width.powi(3), thin, heat]
        .iter()
        .all(|v| v.is_finite() && *v > 0.0)
    {
        return Err(GradedError::InvalidInput("box, density or thermal energy"));
    }
    if galaxy.gas.len() <= NEIGHBOURS || galaxy.gas.len() > u32::MAX as usize - MAX_ATMOSPHERE {
        return Err(GradedError::InvalidInput("disc site count"));
    }
    if !(0.0..=1.0).contains(&galaxy.metals) {
        return Err(GradedError::InvalidInput("metal fraction"));
    }
    for (i, &(_, velocity, mass, energy)) in galaxy.gas.iter().enumerate() {
        if !(velocity.into_iter().all(f64::is_finite)
            && mass.is_finite()
            && mass > 0.0
            && energy.is_finite()
            && energy > 0.0)
        {
            return Err(GasError::Empty(i).into());
        }
    }
    galaxy.around = Vec::new();
    let (gas, bodies) = assemble_with(vec![galaxy], width, thin, heat, |sites, _| {
        fill(sites, width, MAX_ATMOSPHERE)
    })?;
    for (i, q) in gas.cells.iter().enumerate() {
        let volume = gas.mesh.shapes[i].volume;
        let thermal = q.thermal();
        if !(volume.is_finite()
            && volume > 0.0
            && q.mass.is_finite()
            && q.mass > 0.0
            && thermal.is_finite()
            && thermal > 0.0)
        {
            return Err(GasError::Empty(i).into());
        }
    }
    Ok((gas, bodies))
}

#[derive(Clone, Copy)]
struct Size {
    pitch: f64,
    /// Distance to the nearest disc site, capped beyond the largest exclusion radius.
    distance: f64,
}

/// Lower envelope of cones in physical space. A local change of disc sampling
/// propagates gradually, including across boundaries between nearest owners.
struct Sizing {
    search: Search,
    base: Vec<f64>,
    minimum: Vec<f64>,
    cap: f64,
}

impl Sizing {
    fn new(sites: &[Vec3], width: f64) -> Result<Self, GradedError> {
        let domain = Domain::cube(width, false);
        if let Some(i) = sites.iter().position(|&p| !domain.contains(p)) {
            return Err(GasError::Mesh(MeshError::Outside(i)).into());
        }
        let search = Search::new(sites);
        let cap = width / 16.0;
        let mut base = Vec::with_capacity(sites.len());
        let mut nearest = Vec::with_capacity(NEIGHBOURS + 2);
        for (i, &point) in sites.iter().enumerate() {
            nearest.clear();
            // Includes self. This statistic sizes generators, never an O1 stencil.
            search.nearest(point, NEIGHBOURS + 1, &mut nearest);
            if nearest[1].0 == 0.0 {
                return Err(GasError::Mesh(MeshError::Coincident(i)).into());
            }
            let pitch = (0.55 * nearest[NEIGHBOURS].0.sqrt()).min(cap);
            if pitch < width / f64::from(1 << MAX_LEVEL) {
                return Err(GradedError::TooFine(i));
            }
            base.push(pitch);
        }
        let mut sizing = Self {
            search,
            base,
            minimum: Vec::new(),
            cap,
        };
        sizing.index(0);
        Ok(sizing)
    }

    fn index(&mut self, node: u32) -> f64 {
        let low = match self.search.parts(node) {
            Parts::Nodes([a, b]) => self.index(a).min(self.index(b)),
            Parts::Points(ids, _) => ids
                .iter()
                .map(|&id| self.base[id as usize])
                .fold(self.cap, f64::min),
        };
        let i = node as usize;
        if self.minimum.len() <= i {
            self.minimum.resize(i + 1, self.cap);
        }
        self.minimum[i] = low;
        low
    }

    fn at(&self, x: Vec3) -> Size {
        let mut best = Size {
            pitch: self.cap,
            distance: CLEARANCE * self.cap,
        };
        self.visit(0, x, &mut best);
        best
    }

    fn visit(&self, node: u32, x: Vec3, best: &mut Size) {
        match self.search.parts(node) {
            Parts::Nodes(children) => {
                let mut next = children.map(|i| {
                    let (lo, hi) = self.search.bounds(i);
                    (apart(x, lo, hi).sqrt(), i)
                });
                if next[0].0 > next[1].0 {
                    next.swap(0, 1);
                }
                for (d, i) in next {
                    // Prune only if the entire node cannot improve either minimum.
                    if d < best.distance || self.minimum[i as usize] + GROWTH * d < best.pitch {
                        self.visit(i, x, best);
                    }
                }
            }
            Parts::Points(ids, points) => {
                for (&id, &p) in ids.iter().zip(points) {
                    let v = sub(p, x);
                    let d = dot(v, v).sqrt();
                    best.distance = best.distance.min(d);
                    best.pitch = best.pitch.min(self.base[id as usize] + GROWTH * d);
                }
            }
        }
    }
}

type Bin = (u32, [i32; 3]);

/// A spatial index for accepted atmospheric generators, queried in fixed order.
/// The random hash seed never participates in traversal or point selection.
#[derive(Default)]
struct Accepted {
    bins: HashMap<Bin, Vec<(Vec3, f64)>>,
}

impl Accepted {
    fn insert(&mut self, point: Vec3, pitch: f64, width: f64) -> bool {
        let level = ((width / pitch) as u32).ilog2();
        let size = |k| width / f64::from(1_u32 << k);
        // For a conflicting pair, d < (s+t)/2 and |s-t| <= 0.18 d.
        // Hence d < s/0.91 and the pitches differ by a factor below 1.2.
        // A 1.2 s box in this bin level and its two neighbours is sufficient.
        for k in level - 1..=level + 1 {
            let bin = size(k);
            let low = point.map(|x| ((x - 1.2 * pitch) / bin).floor() as i32);
            let high = point.map(|x| ((x + 1.2 * pitch) / bin).floor() as i32);
            for i in low[0]..=high[0] {
                for j in low[1]..=high[1] {
                    for l in low[2]..=high[2] {
                        if let Some(near) = self.bins.get(&(k, [i, j, l])) {
                            for &(other, t) in near {
                                let v = sub(point, other);
                                if dot(v, v) < (0.5 * (pitch + t)).powi(2) {
                                    return false;
                                }
                            }
                        }
                    }
                }
            }
        }
        let bin = point.map(|x| (x / size(level)).floor() as i32);
        self.bins
            .entry((level, bin))
            .or_default()
            .push((point, pitch));
        true
    }
}

struct Fill<'a> {
    sites: &'a mut Vec<Vec3>,
    sizing: Sizing,
    accepted: Accepted,
    random: Random,
    width: f64,
    cubes: usize,
    limit: usize,
}

impl Fill<'_> {
    /// Keep a central disc layer free of atmospheric generators even if the
    /// supplied disc undersamples it. This says nothing about cell centroids.
    fn protected(&self, point: Vec3, half: f64) -> bool {
        let [x, y, z] = sub(point, [0.5 * self.width; 3]);
        let outer = (x.abs() + half).hypot(y.abs() + half);
        let height = (0.16 - 0.1 * (outer - 9.0).max(0.0)).min(self.width / 32.0);
        z.abs() + half < height
    }

    fn cube(&mut self, center: Vec3, side: f64) -> Result<(), GradedError> {
        self.cubes += 1;
        if self.cubes > MAX_CUBES {
            return Err(GradedError::Limit("proposal cubes", MAX_CUBES));
        }
        if self.protected(center, 0.5 * side) {
            return Ok(());
        }
        let size = self.sizing.at(center);
        let reach = 0.5 * 3.0_f64.sqrt() * side;
        // Distance and pitch are 1- and GROWTH-Lipschitz, respectively.
        if size.distance + reach < CLEARANCE * (size.pitch - GROWTH * reach) {
            return Ok(());
        }
        if side > 1.35 * size.pitch {
            for child in 0..8 {
                let next = std::array::from_fn(|k| {
                    let offset = if child & (1 << k) == 0 { -0.25 } else { 0.25 };
                    center[k] + offset * side
                });
                self.cube(next, 0.5 * side)?;
            }
            return Ok(());
        }
        // Jitter one proposal within each octant. The continuous sizing field,
        // not an octree level, determines the actual separation across leaves.
        let first = (8.0 * self.random.next()) as usize;
        for i in 0..8 {
            let point = std::array::from_fn(|k| {
                let octant = ((first ^ i) >> k) & 1;
                center[k] + side * (0.5 * octant as f64 + 0.4 * self.random.next() - 0.45)
            });
            if self.protected(point, 0.0) {
                continue;
            }
            let Size { pitch, distance } = self.sizing.at(point);
            if distance < CLEARANCE * pitch
                || point.iter().any(|&x| x.min(self.width - x) < 0.3 * pitch)
                || !self.accepted.insert(point, pitch, self.width)
            {
                continue;
            }
            if self.sites.len() - self.sizing.base.len() == self.limit {
                return Err(GradedError::Limit("atmospheric sites", self.limit));
            }
            self.sites.push(point);
        }
        Ok(())
    }
}

fn fill(sites: &mut Vec<Vec3>, width: f64, limit: usize) -> Result<(), GradedError> {
    let sizing = Sizing::new(sites, width)?;
    fill_with(sites, width, limit, sizing)
}

fn fill_with(
    sites: &mut Vec<Vec3>,
    width: f64,
    limit: usize,
    sizing: Sizing,
) -> Result<(), GradedError> {
    let mut fill = Fill {
        sites,
        sizing,
        accepted: Accepted::default(),
        random: Random(0x6772_6164_6564_0001),
        width,
        cubes: 0,
        limit,
    };
    fill.cube([0.5 * width; 3], width)?;
    if fill.sites.len() == fill.sizing.base.len() {
        return Err(GradedError::InvalidInput("no space for atmosphere"));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::vector::norm;

    fn points() -> Vec<Vec3> {
        (0..27)
            .map(|i| {
                let [x, y, z] = [i % 3, i / 3 % 3, i / 9].map(f64::from);
                [15.0 + x, 15.0 + 0.6 * y, 16.0 + 0.1 * z]
            })
            .collect()
    }

    #[test]
    fn envelope_matches_an_exhaustive_search() {
        let sites = points();
        let sizing = Sizing::new(&sites, 32.0).unwrap();
        let base: Vec<_> = sites
            .iter()
            .map(|&x| {
                let mut distances: Vec<_> = sites.iter().map(|&p| norm(sub(p, x))).collect();
                distances.sort_by(f64::total_cmp);
                (0.55 * distances[12]).min(2.0)
            })
            .collect();
        assert_eq!(sizing.base, base);
        for i in 0..=96 {
            let x = [15.6, 15.1, 16.0 + f64::from(i) / 8.0];
            let mut pitch = 2.0_f64;
            let mut distance = 1.15 * pitch;
            for (&p, &a) in sites.iter().zip(&base) {
                let d = norm(sub(p, x));
                pitch = pitch.min(a + 0.18 * d);
                distance = distance.min(d);
            }
            let actual = sizing.at(x);
            assert_eq!(actual.pitch, pitch);
            assert_eq!(actual.distance, distance);
        }
    }

    #[test]
    fn boundary_between_bin_sizes_does_not_hide_conflicts() {
        let mut bins = Accepted::default();
        let mut accepted: Vec<(Vec3, f64)> = Vec::new();
        for i in 0..800 {
            let point = [
                0.125 * f64::from((i * 37) % 97),
                4.0 + 0.125 * f64::from(i % 11),
                4.0,
            ];
            let pitch = (0.12 + 0.18 * norm(sub(point, [4.0; 3]))).min(1.0);
            let clear = accepted.iter().all(|&(other, size)| {
                let delta = sub(point, other);
                dot(delta, delta) >= ((size + pitch) / 2.0).powi(2)
            });
            assert_eq!(bins.insert(point, pitch, 16.0), clear);
            if clear {
                accepted.push((point, pitch));
            }
        }
    }

    #[test]
    fn exhausting_the_site_budget_is_an_error() {
        assert_eq!(
            fill(&mut points(), 32.0, 1),
            Err(GradedError::Limit("atmospheric sites", 1))
        );
    }
}
