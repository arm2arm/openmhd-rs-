//! Serial real-owner geometry for O1 of the conducting-box fit.
//! A support is an input to a fit. It carries no rank or accuracy verdict.

use super::{Boundary3, BoundaryPatch3, Domain3, GeometryError3, Vec3, exact::D};
use galaxy_types::CellId;
use std::collections::{BTreeMap, BTreeSet};

pub mod design;
pub mod qr;
pub mod trace;

/// One cell in a single fixed geometry. Lengths use the box coordinates.
/// Supply the physical diameter, not the site's reach or a fitted scale.
#[derive(Clone, Debug)]
pub struct Cell {
    pub id: CellId,
    pub centre: Vec3,
    pub volume: f64,
    pub diameter: f64,
    pub neighbours: Vec<CellId>,
    pub walls: Vec<BoundaryPatch3>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Field {
    VectorPotential,
    CleaningScalar,
}

/// Only proceed to a larger support after a retryable downstream failure.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Attempt {
    First,
    Second,
    Last,
}

impl Attempt {
    pub fn rings_radius(self) -> (usize, u8) {
        match self {
            Self::First => (2, 4),
            Self::Second => (4, 6),
            Self::Last => (6, 8),
        }
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Resolution {
    Opposite,
    Diameter,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum Error {
    InvalidDomain,
    InvalidWallChart,
    /// The fixed dyadic fixture path cannot represent this chart exactly.
    InexactChart,
    InvalidCell(CellId),
    DuplicateCell(CellId),
    MissingCell(CellId),
    InvalidFace(CellId, CellId),
    Arithmetic,
    BoundaryResolutionUnresolved(Resolution),
    /// Diagnostic IDs only. There is deliberately no partial design.
    BoundaryStencilCapacity(Vec<CellId>),
}

impl From<GeometryError3> for Error {
    fn from(_: GeometryError3) -> Self {
        Self::Arithmetic
    }
}

/// One scalar observation block. For A, repeat it in x,y,z component order.
#[derive(Clone, Debug, PartialEq)]
pub struct Observation {
    pub owner: CellId,
    pub displacement: Vec3,
    pub monomials: Vec<f64>,
    /// Square of the objective weight W, not W itself or sqrt(W).
    pub weight_squared: f64,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Support {
    pub target: CellId,
    pub field: Field,
    pub attempt: Attempt,
    pub h: f64,
    /// Physical plane offsets in the target chart, ordered by axis then side.
    pub walls: Vec<(BoundaryPatch3, f64)>,
    pub rows: Vec<Observation>,
}

/// A closed, complete real-cell graph supplied by the geometry owner.
/// Validate identities and reciprocity once before looking up targets.
pub struct Graph<'a> {
    domain: Domain3,
    cells: BTreeMap<CellId, &'a Cell>,
}

fn inside(d: Domain3, p: Vec3) -> bool {
    (0..3).all(|k| d.anchor[k] < p[k] && p[k] < d.anchor[k] + d.width[k])
}

impl<'a> Graph<'a> {
    pub fn new(domain: Domain3, cells: &'a [Cell]) -> Result<Self, Error> {
        if domain.boundary != Boundary3::Bounded
            || cells.is_empty()
            || !(0..3).all(|k| {
                let lo = domain.anchor[k];
                let hi = lo + domain.width[k];
                lo.is_finite() && hi.is_finite() && hi > lo
            })
        {
            return Err(Error::InvalidDomain);
        }
        let mut lookup = BTreeMap::new();
        for cell in cells {
            if !inside(domain, cell.centre)
                || ![cell.volume, cell.diameter]
                    .iter()
                    .all(|v| v.is_finite() && *v > 0.)
                || cell.walls.iter().any(|w| w.0 >= 6)
                || cell.walls.iter().collect::<BTreeSet<_>>().len() != cell.walls.len()
            {
                return Err(Error::InvalidCell(cell.id));
            }
            if lookup.insert(cell.id, cell).is_some() {
                return Err(Error::DuplicateCell(cell.id));
            }
        }
        for cell in cells {
            let mut seen = BTreeSet::new();
            for &id in &cell.neighbours {
                let other = lookup.get(&id).ok_or(Error::MissingCell(id))?;
                if id == cell.id || !seen.insert(id) || !other.neighbours.contains(&cell.id) {
                    return Err(Error::InvalidFace(cell.id, id));
                }
            }
        }
        Ok(Self {
            domain,
            cells: lookup,
        })
    }

    /// Build the complete selected observation set. Traversal includes
    /// intermediate cells outside the eventual distance cut.
    pub fn support(
        &self,
        target: CellId,
        field: Field,
        attempt: Attempt,
    ) -> Result<Support, Error> {
        let cell = self.cells.get(&target).ok_or(Error::MissingCell(target))?;
        let h = cell.volume.cbrt();
        let mut planes = cell.walls.clone();
        planes.sort_unstable();
        if planes.windows(2).any(|p| p[0].0 / 2 == p[1].0 / 2) {
            return Err(Error::BoundaryResolutionUnresolved(Resolution::Opposite));
        }
        let scaled = |n: u8| D::from_f64(h).mul(&D::from_f64(f64::from(n)));
        if D::from_f64(cell.diameter).cmp(&scaled(8)?)?.is_gt() {
            return Err(Error::BoundaryResolutionUnresolved(Resolution::Diameter));
        }
        let mut walls = Vec::with_capacity(planes.len());
        for patch in planes {
            let k = usize::from(patch.0 / 2);
            let mut face = self.domain.anchor[k];
            if patch.0 % 2 == 1 {
                face += self.domain.width[k];
            }
            let offset = (face - cell.centre[k]) / h;
            if !offset.is_finite() || offset == 0. {
                return Err(Error::Arithmetic);
            }
            walls.push((patch, offset));
        }

        let (rings, radius) = attempt.rings_radius();
        let mut visited = BTreeSet::from([target]);
        let mut frontier = vec![target];
        for _ in 0..rings {
            let mut next = Vec::new();
            for owner in frontier {
                for &j in &self.cells[&owner].neighbours {
                    if visited.insert(j) {
                        next.push(j);
                    }
                }
            }
            frontier = next;
        }
        let limit = scaled(radius)?;
        let limit2 = limit.mul(&limit)?;
        let mut ids = Vec::new();
        for id in visited {
            let other = self.cells[&id];
            let mut distance2 = D::zero();
            for (p, q) in other.centre.into_iter().zip(cell.centre) {
                let dx = D::from_f64(p).sub(&D::from_f64(q))?;
                distance2 = distance2.add(&dx.mul(&dx)?)?;
            }
            if !distance2.cmp(&limit2)?.is_gt() {
                ids.push(id);
            }
        }
        if ids.len() > 256 {
            return Err(Error::BoundaryStencilCapacity(ids));
        }
        let cubic = field == Field::CleaningScalar && walls.len() == 3;
        let mut rows = Vec::with_capacity(ids.len());
        for id in ids {
            let p = self.cells[&id].centre;
            let d: Vec3 = std::array::from_fn(|k| (p[k] - cell.centre[k]) / h);
            if (0..3).any(|k| !d[k].is_finite() || (p[k] != cell.centre[k] && d[k] == 0.)) {
                return Err(Error::Arithmetic);
            }
            let [x, y, z] = d;
            let weight_squared = 1. / (1. + (x * x + y * y + z * z));
            rows.push(Observation {
                owner: id,
                displacement: d,
                monomials: basis(d, cubic),
                weight_squared,
            });
        }
        Ok(Support {
            target,
            field,
            attempt,
            h,
            walls,
            rows,
        })
    }
}

// O1's P2 and P3 have distinct orderings even in their degree-two block.
// The periodic cubic fit also uses another order and omits the factorials.
fn basis([x, y, z]: Vec3, cubic: bool) -> Vec<f64> {
    let [xx, yy, zz] = [x, y, z].map(|v| v * v / 2.);
    if cubic {
        vec![
            1.,
            x,
            y,
            z,
            xx,
            x * y,
            x * z,
            yy,
            y * z,
            zz,
            xx * x / 3.,
            xx * y,
            xx * z,
            x * yy,
            x * y * z,
            x * zz,
            yy * y / 3.,
            yy * z,
            y * zz,
            zz * z / 3.,
        ]
    } else {
        vec![1., x, y, z, xx, yy, zz, x * y, x * z, y * z]
    }
}
