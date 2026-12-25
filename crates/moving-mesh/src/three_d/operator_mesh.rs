//! Geometry needed by the static centroid operators. Face coordinates live
//! in the left owner's chart; winding labels and wrapped images are distinct.
use super::fit::{FitError3, FitOrder3, PointFit3, SampleKey3, StencilSample3};
use super::{Boundary3, Domain3, Image3, SupportedGeometry3, ValidatedGeometry3, Vec3};
pub use galaxy_types::CellId;
use mhd_parallel::peers::Words;
use std::collections::{BTreeMap, BTreeSet};
use std::sync::{Arc, OnceLock};
mod surfaces;
pub use surfaces::FaceEndpoints3;
use surfaces::Surfaces;

mod adjacency;
use adjacency::{Adjacency, add_side, check_surface};
mod cells;
use cells::Cells;
type Rows = Vec<Vec<(usize, bool)>>;
type RingReader<'a> = dyn Fn(usize, &mut Vec<(usize, bool)>) -> Result<(), FitError3> + 'a;

/// Traverse the canonical faces once before their remote payloads are
/// discarded. Each cell sees ascending ordinals and a self-image sees the
/// positive side first, exactly as in the checked packed fan.
pub(super) fn check_streamed_closure(
    g: &ValidatedGeometry3,
    mut observe: impl FnMut(usize, &super::SharedFace3),
) -> Result<(), super::GeometryError3> {
    let mut sums = vec![([0.; 3], 0.); g.cells().len()];
    for j in 0..g.face_count() {
        let row = g.metric_row(j, true)?;
        let face = surfaces::from_row(g, &row);
        check_surface(&face, sums.len(), Boundary3::Periodic)
            .map_err(|_| super::GeometryError3::InvalidTopology("invalid closure surface"))?;
        let right = face.right.ok_or(super::GeometryError3::InvalidLocalIndex)?;
        for (i, forward) in [(face.left, true), (right, false)] {
            let (closure, area) = &mut sums[i];
            add_side(&face, forward, closure, area);
        }
        observe(j, &row);
    }
    for (closure, area) in sums {
        adjacency::check_closure(closure, area)
            .map_err(|_| super::GeometryError3::InvalidTopology("signed area closure"))?;
    }
    Ok(())
}

mod metric;
pub use metric::{MetricIndex3, MetricRadius3, MetricSupport3};

#[derive(Debug, Clone, Copy)]
pub struct OperatorCell3 {
    pub id: CellId,
    pub winding: Image3,
    pub centroid: Vec3,
    pub volume: f64,
}
#[derive(Debug, Clone, Copy)]
pub struct OperatorFace3 {
    pub left: usize,
    pub right: Option<usize>,
    pub right_image: Image3,
    pub area: f64,
    pub normal: Vec3,
    pub centroid: Vec3,
}
#[derive(Debug, Clone)]
pub struct OperatorMesh3 {
    domain: Domain3,
    cells: Cells,
    faces: Surfaces,
    adjacent: Adjacency,
    restored: OnceLock<Rows>,
    // Independent side counts from metric closure on a restricted build.
    degrees: Vec<u32>,
    /// The only cells with rows if a peer keeps no other faces.
    near: Option<Arc<[bool]>>,
}
#[derive(Debug, Clone)]
pub struct MeshFit3 {
    pub fit: PointFit3,
    /// Real cell for each sorted stencil row, including repeated owners.
    pub owners: Vec<usize>,
    pub rings: u8,
    pub rejected_supports: Vec<(u8, FitError3)>,
}
impl MeshFit3 {
    /// All values as words for [`Self::read`], without the cell identities.
    pub fn write(&self, out: &mut Vec<f64>) {
        out.push(self.owners.len() as f64);
        out.extend(self.owners.iter().map(|&i| i as f64));
        out.push(f64::from(self.rings));
        out.push(self.rejected_supports.len() as f64);
        for &(ring, error) in &self.rejected_supports {
            out.extend([f64::from(ring), f64::from(error.code())]);
        }
        self.fit.write(out);
    }

    /// The fit from its words. `id` is the identity of a cell of the mesh.
    pub fn read(words: &mut Words<'_>, id: impl Fn(usize) -> Option<CellId>) -> Option<Self> {
        let count = words.index()?;
        let owners: Vec<_> = words.take(count)?.iter().map(|&i| i as usize).collect();
        let rings = words.index()? as u8;
        let rejected = words.index()?;
        let rejected = (0..rejected).map(|_| {
            let ring = words.index()? as u8;
            Some((ring, FitError3::from_code(words.index()? as u8)?))
        });
        let rejected_supports = rejected.collect::<Option<_>>()?;
        let ids = owners.iter().map(|&i| id(i)).collect::<Option<Vec<_>>>()?;
        Some(Self {
            fit: PointFit3::read(words, &ids)?,
            owners,
            rings,
            rejected_supports,
        })
    }
}
fn image_sum(a: Image3, b: Image3) -> Result<Image3, FitError3> {
    let mut v = [0; 3];
    for (i, x) in v.iter_mut().enumerate() {
        *x = a.0[i].checked_add(b.0[i]).ok_or(FitError3::ImageOverflow)?;
    }
    Ok(Image3(v))
}
impl OperatorMesh3 {
    pub fn from_validated(g: &ValidatedGeometry3) -> Result<Self, FitError3> {
        Self::validated(g, None, None, None)
    }

    /// Check every surface and closure, but allocate cell-to-face rows
    /// only for this rank's transport stencil. Off-cut queries through
    /// incidences() still recover a complete view on demand.
    pub fn from_validated_for(g: &ValidatedGeometry3, keep: &[bool]) -> Result<Self, FitError3> {
        Self::validated(g, Some(keep), None, None)
    }

    /// Retain the moving geometry's immutable catalogue instead of allocating
    /// extra cell and face arrays. The audit counts distinct face reads
    /// after validation, including parallel reads from any clone.
    pub fn from_supported_for(
        support: &Arc<SupportedGeometry3>,
        keep: &[bool],
        audit: bool,
    ) -> Result<Self, FitError3> {
        Self::validated(
            support.geometry(),
            Some(keep),
            Some(Surfaces::shared(Arc::clone(support), audit)),
            None,
        )
    }

    /// Validate one complete ordered fan at a time and retain only the
    /// transport cut. The reader resolves periodic neighbours against the
    /// current geometry, even for cells outside this rank's cut.
    pub fn from_supported_rings(
        support: &Arc<SupportedGeometry3>,
        keep: &[bool],
        read: impl Fn(usize, &mut Vec<(usize, bool)>) -> Result<(), FitError3>,
    ) -> Result<Self, FitError3> {
        Self::validated(
            support.geometry(),
            Some(keep),
            Some(Surfaces::shared(Arc::clone(support), false)),
            Some(&read),
        )
    }

    /// True only for a view onto this exact immutable geometric support.
    pub fn shares_support(&self, support: &Arc<SupportedGeometry3>) -> bool {
        matches!(&self.faces, Surfaces::Shared { support: source, .. } if Arc::ptr_eq(source, support))
    }

    fn validated(
        g: &ValidatedGeometry3,
        keep: Option<&[bool]>,
        view: Option<Surfaces>,
        read: Option<&RingReader<'_>>,
    ) -> Result<Self, FitError3> {
        if keep.is_some_and(|keep| {
            keep.len() != g.cells().len()
                || g.domain().boundary != Boundary3::Periodic
                || !g.face_keys().is_sorted_by(|a, b| a < b)
        }) {
            return Err(FitError3::InvalidSample);
        }
        let cells = match &view {
            Some(Surfaces::Shared { support, .. }) => Cells::shared(support),
            _ => Cells::dense(g),
        };
        // Among peers with near faces only, the other cells have no rows.
        let near = g.near().map(|near| Arc::from(near.cells()));
        if near.is_some() && (keep.is_some() || read.is_some()) {
            return Err(FitError3::InvalidSample);
        }
        let faces = view.unwrap_or_else(|| {
            Surfaces::Stored(
                (0..g.face_count())
                    .map(|j| surfaces::project(g, j))
                    .collect(),
            )
        });
        Self::assemble(g.domain(), cells, faces, keep, near, read)
    }
    /// A shared-face metric view, including checked incidence and closure.
    /// Imported metrics need their own geometric provenance.
    pub fn from_metrics(
        domain: Domain3,
        cells: Vec<OperatorCell3>,
        faces: Vec<OperatorFace3>,
    ) -> Result<Self, FitError3> {
        Self::assemble(
            domain,
            Cells::Stored(cells),
            Surfaces::Stored(faces),
            None,
            None,
            None,
        )
    }
    fn assemble(
        domain: Domain3,
        cells: Cells,
        faces: Surfaces,
        keep: Option<&[bool]>,
        near: Option<Arc<[bool]>>,
        read: Option<&RingReader<'_>>,
    ) -> Result<Self, FitError3> {
        let good = |v: Vec3| v.into_iter().all(f64::is_finite);
        if !good(domain.anchor)
            || !domain.width.into_iter().all(|x| x.is_finite() && x > 0.)
            || cells.len() == 0
        {
            return Err(FitError3::InvalidSample);
        }
        let mut previous = None;
        for c in cells.iter() {
            if previous.is_some_and(|id| id >= c.id)
                || !good(c.centroid)
                || !c.volume.is_finite()
                || c.volume <= 0.
            {
                return Err(FitError3::InvalidSample);
            }
            previous = Some(c.id);
        }
        let n = cells.len();
        let mut degrees = Vec::new();
        if keep.is_some() {
            degrees = vec![0u32; n];
            for j in 0..faces.len() {
                let f = faces.endpoints(j);
                for i in [f.left, f.right.ok_or(FitError3::UnsupportedBoundary)?] {
                    let count = degrees.get_mut(i).ok_or(FitError3::InvalidSample)?;
                    *count = count.checked_add(1).ok_or(FitError3::SampleLimit)?;
                }
            }
            if degrees.iter().any(|&count| count < 4) {
                return Err(FitError3::InvalidSample);
            }
        }
        let adjacent = if let (Some(keep), Some(read)) = (keep, read) {
            Adjacency::packed(&faces, keep, &degrees, read)?
        } else {
            Self::assemble_rows(domain, n, &faces, keep, near.as_deref(), &degrees)?
        };
        let v: f64 = cells.iter().map(|c| c.volume).sum();
        let box_v: f64 = domain.width.iter().product();
        if !box_v.is_finite() || (v - box_v).abs() > 1e-9 * box_v {
            return Err(FitError3::InvalidVolume);
        }
        Ok(Self {
            domain,
            cells,
            faces,
            adjacent,
            restored: OnceLock::new(),
            degrees,
            near,
        })
    }

    fn assemble_rows(
        domain: Domain3,
        n: usize,
        faces: &Surfaces,
        keep: Option<&[bool]>,
        near: Option<&[bool]>,
        degrees: &[u32],
    ) -> Result<Adjacency, FitError3> {
        let mut adjacent = vec![Vec::new(); n];
        if let Some(keep) = keep {
            for ((row, &count), &selected) in adjacent.iter_mut().zip(degrees).zip(keep) {
                if selected {
                    row.reserve_exact(count as usize);
                }
            }
        }
        let mut closure = vec![[0.; 3]; n];
        let mut areas = vec![0.; n];
        for k in 0..faces.len() {
            let f = faces.metric(k);
            check_surface(&f, n, domain.boundary)?;
            for (i, forward) in [(Some(f.left), true), (f.right, false)] {
                if let Some(i) = i.filter(|&i| near.is_none_or(|near| near[i])) {
                    if keep.is_none_or(|m| m[i]) {
                        adjacent[i].push((k, forward));
                    }
                    add_side(&f, forward, &mut closure[i], &mut areas[i]);
                }
            }
        }
        let short = |(i, r): (usize, &Vec<_>)| r.len() < 4 && near.is_none_or(|near| near[i]);
        if (keep.is_none() && adjacent.iter().enumerate().any(short))
            || closure
                .iter()
                .zip(areas)
                .any(|(v, area)| v.iter().any(|x| x.abs() > 1e-9 * area))
        {
            return Err(FitError3::InvalidSample);
        }
        Ok(Adjacency::Dense(adjacent))
    }
    pub fn domain(&self) -> Domain3 {
        self.domain
    }
    /// Explicit contiguous view. Shared geometries populate it once on demand.
    pub fn cells(&self) -> &[OperatorCell3] {
        self.cells.slice()
    }
    pub fn cell_count(&self) -> usize {
        self.cells.len()
    }
    /// Project one canonical cell without requesting the contiguous view.
    #[inline]
    pub fn cell_at(&self, i: usize) -> OperatorCell3 {
        self.cells.at(i)
    }
    /// Bounds-checked projection when a source supplies the cell index.
    pub fn get_cell(&self, i: usize) -> Option<OperatorCell3> {
        self.cells.get(i)
    }
    /// Ordered cell metrics without a second resident catalogue.
    pub fn cell_metrics(&self) -> impl ExactSizeIterator<Item = OperatorCell3> + '_ {
        self.cells.iter()
    }
    /// Global count, allocated projected slots, slot width and shared flag.
    pub fn cell_storage(&self) -> [usize; 4] {
        self.cells.storage()
    }
    /// A complete slice. Explicit requests materialize all projected rows.
    pub fn faces(&self) -> &[OperatorFace3] {
        self.faces.slice()
    }
    pub fn face_count(&self) -> usize {
        self.faces.len()
    }
    /// One metric in the canonical left generator chart.
    pub fn face_at(&self, j: usize) -> OperatorFace3 {
        self.faces.read(j)
    }
    /// Endpoints for one canonical face, without a metric read.
    pub fn endpoints_at(&self, j: usize) -> FaceEndpoints3 {
        self.faces.endpoints(j)
    }
    /// Cell indices and wrapped images in the same order as faces().
    pub fn face_endpoints(&self) -> impl ExactSizeIterator<Item = FaceEndpoints3> + '_ {
        (0..self.face_count()).map(|j| self.faces.endpoints(j))
    }
    /// Face count, additional allocated metric slots, bytes per slot, shared
    /// catalogue flag, and distinct audited reads (zero when not auditing).
    pub fn face_storage(&self) -> [usize; 5] {
        self.faces.storage()
    }
    /// Release the temporary rings used to build the quadratic fits once
    /// the transport rows have been chosen. Keep the public mesh interface
    /// complete. If an independent consumer requests a discarded row, one
    /// ordered face pass recovers all missing rows, even under Rayon.
    pub fn retain_incidences(&mut self, keep: &[bool]) -> Result<(), FitError3> {
        let Adjacency::Dense(adjacent) = &mut self.adjacent else {
            return Err(FitError3::InvalidSample);
        };
        if keep.len() != self.cells.len() || adjacent.iter().any(Vec::is_empty) {
            return Err(FitError3::InvalidSample);
        }
        for (row, &retain) in adjacent.iter_mut().zip(keep) {
            if retain {
                row.shrink_to_fit();
            } else {
                *row = Vec::new();
            }
        }
        Ok(())
    }

    /// Resident rows, live entries, allocated slots, bytes per slot and
    /// whether a later query restored the omitted rows. Excludes headers.
    pub fn incidence_storage(&self) -> [usize; 5] {
        let [rows, entries, slots] = self.adjacent.storage();
        let mut totals = [
            rows,
            entries,
            slots,
            std::mem::size_of::<(usize, bool)>(),
            usize::from(self.restored.get().is_some()),
        ];
        for row in self.restored.get().into_iter().flatten() {
            totals[0] += usize::from(!row.is_empty());
            totals[1] += row.len();
            totals[2] += row.capacity();
        }
        totals
    }

    pub fn incidences(&self, i: usize) -> &[(usize, bool)] {
        let row = self.adjacent.row(i);
        if !row.is_empty() {
            return row;
        }
        assert!(
            self.near.as_ref().is_none_or(|near| near[i]),
            "a peer has no faces of cell {i}"
        );
        &self.restored.get_or_init(|| {
            let mut rows = vec![Vec::new(); self.cells.len()];
            for (j, f) in self.face_endpoints().enumerate() {
                if self.adjacent.row(f.left).is_empty() {
                    rows[f.left].push((j, true));
                }
                if let Some(r) = f.right
                    && self.adjacent.row(r).is_empty()
                {
                    rows[r].push((j, false));
                }
            }
            rows
        })[i]
    }
    pub fn lifted(&self, cell: usize, image: Image3) -> Vec3 {
        let centroid = self.cell_at(cell).centroid;
        std::array::from_fn(|k| centroid[k] + image.0[k] as f64 * self.domain.width[k])
    }
    pub fn fit(&self, owner: usize, order: FitOrder3) -> Result<MeshFit3, FitError3> {
        self.fit_inner(owner, order, None)
    }

    /// Whether only the cells near one peer have rows.
    pub fn has_near_rows(&self) -> bool {
        self.near.is_some()
    }

    /// Whether this operator was built directly from a selected set of rows.
    pub fn restricted_setup(&self) -> bool {
        !self.degrees.is_empty()
    }

    /// Size of the extra count table used to verify temporary rings.
    pub fn degree_storage(&self) -> usize {
        self.degrees.capacity() * std::mem::size_of::<u32>()
    }

    /// Rebuild nonresident rings in scratch space for one fit. The reader
    /// must return every directed side of that cell in canonical order.
    /// Count and membership are checked against the current surface metric.
    pub fn fit_with_rings(
        &self,
        owner: usize,
        order: FitOrder3,
        read: impl Fn(usize, &mut Vec<(usize, bool)>) -> Result<(), FitError3>,
    ) -> Result<MeshFit3, FitError3> {
        if self.degrees.len() != self.cells.len() {
            return Err(FitError3::InvalidSample);
        }
        self.fit_inner(owner, order, Some(&read))
    }

    fn fit_inner(
        &self,
        owner: usize,
        order: FitOrder3,
        read: Option<&RingReader<'_>>,
    ) -> Result<MeshFit3, FitError3> {
        let center = self.cells.get(owner).ok_or(FitError3::MissingNeighbour)?;
        let mut scratch = Vec::new();
        let mut frontier = vec![(owner, Image3::ZERO)];
        let mut seen = BTreeSet::from([(owner, Image3::ZERO)]);
        let mut rows = BTreeMap::new();
        let mut rejected = Vec::new();
        for ring in 1..=3 {
            let mut next = BTreeSet::new();
            for (from, shift) in frontier {
                let sides = if let Some(load) = read.filter(|_| self.adjacent.row(from).is_empty())
                {
                    scratch.clear();
                    load(from, &mut scratch)?;
                    adjacency::check_ring(&self.faces, self.degrees[from], from, &scratch)?;
                    &scratch[..]
                } else if self.near.as_ref().is_some_and(|near| !near[from]) {
                    // The next ring lies outside the faces of this peer.
                    return Err(FitError3::MissingNeighbour);
                } else {
                    self.incidences(from)
                };
                for &(fi, forward) in sides {
                    let f = self.faces.endpoints(fi);
                    let right = f.right.ok_or(FitError3::UnsupportedBoundary)?;
                    let (index, step) = if forward {
                        (right, f.right_image)
                    } else {
                        (
                            f.left,
                            f.right_image
                                .checked_neg()
                                .map_err(|_| FitError3::ImageOverflow)?,
                        )
                    };
                    let wrapped = image_sum(shift, step)?;
                    if !seen.insert((index, wrapped)) {
                        continue;
                    }
                    next.insert((index, wrapped));
                    let c = self.cell_at(index);
                    let traj = wrapped
                        .trajectory(center.winding, c.winding)
                        .map_err(|_| FitError3::ImageOverflow)?;
                    let key = SampleKey3 {
                        owner: c.id,
                        image: traj,
                    };
                    let d = std::array::from_fn(|k| {
                        (c.centroid[k] - center.centroid[k])
                            + wrapped.0[k] as f64 * self.domain.width[k]
                    });
                    rows.insert(
                        key,
                        (
                            index,
                            StencilSample3 {
                                key,
                                displacement: d,
                                face_area: (ring == 1).then(|| self.face_at(fi).area),
                            },
                        ),
                    );
                }
            }
            if rows.len() > 256 {
                return Err(FitError3::SampleLimit);
            }
            // The linear area weight is defined only for actual shared faces.
            if order == FitOrder3::Linear || ring >= 2 {
                match PointFit3::build(
                    order,
                    center.volume,
                    rows.values().map(|(_, s)| *s).collect(),
                ) {
                    Ok(fit) => {
                        return Ok(MeshFit3 {
                            fit,
                            owners: rows.values().map(|(i, _)| *i).collect(),
                            rings: ring,
                            rejected_supports: rejected,
                        });
                    }
                    Err(
                        e @ (FitError3::RankDeficient
                        | FitError3::IllConditioned
                        | FitError3::InsufficientSamples
                        | FitError3::PeriodicFitDecisionUnresolved),
                    ) if order != FitOrder3::Linear && ring < 3 => rejected.push((ring, e)),
                    Err(e) => return Err(e),
                }
            }
            frontier = next.into_iter().collect();
        }
        Err(FitError3::InsufficientSamples)
    }
}

#[cfg(test)]
mod incidence_tests {
    use super::*;
    use crate::three_d::{Generator3, HalfSpaceOracle3};

    #[test]
    fn shared_cell_metrics_match_dense_until_explicit_slice_request()
    -> Result<(), Box<dyn std::error::Error>> {
        let domain = Domain3 {
            anchor: [-1., 0., 0.],
            width: [2., 1., 1.],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..8)
            .map(|i| Generator3 {
                id: SampleKey3::from_words(97, i, Image3::ZERO).owner,
                position: [
                    (i % 2) as f64 - 0.5 + 0.01 * i as f64,
                    0.25 + 0.5 * ((i / 2) % 2) as f64,
                    0.25 + 0.5 * (i / 4) as f64,
                ],
                winding: Image3([i as i64 - 3, 0, -1]),
            })
            .collect();
        let support = Arc::new(HalfSpaceOracle3::build_supported_periodic(domain, &sites)?);
        let full = OperatorMesh3::from_validated(support.geometry())?;
        let view = OperatorMesh3::from_supported_for(&support, &[true; 8], false)?;
        let width = size_of::<OperatorCell3>();
        assert_eq!(view.cell_count(), 8);
        assert_eq!(full.cell_storage(), [8, 8, width, 0]);
        assert!(view.get_cell(8).is_none());
        let check = |a: OperatorCell3, b: OperatorCell3| {
            assert_eq!((a.id, a.winding), (b.id, b.winding));
            assert_eq!(a.centroid.map(f64::to_bits), b.centroid.map(f64::to_bits));
            assert_eq!(a.volume.to_bits(), b.volume.to_bits());
        };
        for (i, c) in view.cell_metrics().enumerate() {
            check(c, full.cells()[i]);
            check(view.get_cell(i).unwrap(), full.cells()[i]);
            assert_eq!(view.lifted(i, c.winding), full.lifted(i, c.winding));
        }
        assert_eq!(view.cell_storage(), [8, 0, width, 1]);
        let unrequested = view.clone();
        let slice = std::thread::scope(|scope| {
            let other = scope.spawn(|| view.cells());
            let here = view.cells();
            assert!(std::ptr::eq(here, other.join().unwrap()));
            here
        });
        assert_eq!(slice.len(), 8);
        for (i, &c) in slice.iter().enumerate() {
            check(c, full.cells()[i]);
        }
        assert_eq!(view.cell_storage(), [8, 8, width, 1]);
        assert_eq!(unrequested.cell_storage(), [8, 0, width, 1]);
        assert_eq!(view.face_storage()[1], 0);
        Ok(())
    }

    #[test]
    fn packed_rings_keep_only_the_selected_fans_and_reject_bad_neighbours()
    -> Result<(), Box<dyn std::error::Error>> {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        for n in [1, 2, 4] {
            let sites: Vec<_> = (0..n * n * n)
                .map(|i| Generator3 {
                    id: SampleKey3::from_words(81, i, Image3::ZERO).owner,
                    position: [i % n, (i / n) % n, i / (n * n)]
                        .map(|j| (j as f64 + 0.5) / n as f64),
                    winding: Image3::ZERO,
                })
                .collect();
            let support = Arc::new(HalfSpaceOracle3::build_supported_periodic(domain, &sites)?);
            let full = OperatorMesh3::from_validated(support.geometry())?;
            let read = |i, out: &mut Vec<_>| {
                out.extend_from_slice(full.incidences(i));
                Ok(())
            };
            for cut in 0..3 {
                let keep: Vec<_> = (0..sites.len())
                    .map(|i| cut == 2 || (cut == 1 && i % 3 == 1))
                    .collect();
                let packed = OperatorMesh3::from_supported_rings(&support, &keep, read)?;
                let [rows, live, slots, _, restored] = packed.incidence_storage();
                assert_eq!(rows, keep.iter().filter(|&&b| b).count());
                assert_eq!((live, slots, restored), (6 * rows, 6 * rows, 0));
                let Adjacency::Packed { index, .. } = &packed.adjacent else {
                    panic!("expected a compact index")
                };
                assert_eq!(
                    std::mem::size_of_val(&**index),
                    rows * 2 * size_of::<usize>()
                );
                for (i, &local) in keep.iter().enumerate() {
                    if local {
                        assert_eq!(packed.incidences(i), full.incidences(i));
                    }
                    let fit = packed.fit_with_rings(i, FitOrder3::Quadratic, read)?;
                    let dense = full.fit(i, FitOrder3::Quadratic)?;
                    assert_eq!(fit.owners, dense.owners);
                    assert_eq!(fit.fit.coefficients(), dense.fit.coefficients());
                }
                assert_eq!(packed.incidence_storage()[4], 0);
                assert_eq!(
                    packed.cell_storage(),
                    [sites.len(), 0, size_of::<OperatorCell3>(), 1]
                );
                for i in 0..sites.len() {
                    assert_eq!(packed.incidences(i), full.incidences(i));
                }
                assert_eq!(packed.incidence_storage()[1], 2 * full.face_count());
                // Damage an omitted row as well as a retained row. Neither
                // may pass merely because the incident cell is remote.
                for fault in 0..5 {
                    let trial = OperatorMesh3::from_supported_rings(&support, &keep, |i, row| {
                        read(i, row)?;
                        if i == 0 {
                            match fault {
                                0 => {
                                    row.pop();
                                }
                                1 => row[1] = row[0],
                                2 => row[0].1 = !row[0].1,
                                3 => row[0].0 = full.face_count(),
                                _ => row.swap(0, 1),
                            }
                        }
                        Ok(())
                    });
                    assert!(trial.is_err());
                }
            }
        }
        Ok(())
    }

    #[test]
    fn retained_rows_and_full_recovery_preserve_periodic_orientation()
    -> Result<(), Box<dyn std::error::Error>> {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        for n in [1, 2, 4] {
            let sites: Vec<_> = (0..n * n * n)
                .map(|i| Generator3 {
                    id: SampleKey3::from_words(77, i, Image3::ZERO).owner,
                    position: [i % n, (i / n) % n, i / (n * n)]
                        .map(|j| (j as f64 + 0.5) / n as f64),
                    winding: Image3::ZERO,
                })
                .collect();
            let support = Arc::new(HalfSpaceOracle3::build_supported_periodic(domain, &sites)?);
            let mesh = OperatorMesh3::from_validated(support.geometry())?;
            let mut sparse = mesh.clone();
            let keep: Vec<_> = (0..sites.len()).map(|i| i % 3 == 1).collect();
            let g = support.geometry();
            assert!(OperatorMesh3::from_validated_for(g, &keep[1..]).is_err());
            let direct = OperatorMesh3::from_validated_for(g, &keep)?;
            assert!(OperatorMesh3::from_supported_for(&support, &keep[1..], true).is_err());
            let view = OperatorMesh3::from_supported_for(&support, &keep, true)?;
            assert!(view.face_endpoints().eq(direct.face_endpoints()));
            assert_eq!(view.face_storage()[4], 0);
            let projected = view.clone();
            for j in (0..mesh.face_count()).rev() {
                let v = projected.face_at(j);
                let d = &mesh.faces()[j];
                assert_eq!(
                    (v.left, v.right, v.right_image),
                    (d.left, d.right, d.right_image)
                );
                assert_eq!(v.area.to_bits(), d.area.to_bits());
                assert_eq!(v.normal.map(f64::to_bits), d.normal.map(f64::to_bits));
                assert_eq!(v.centroid.map(f64::to_bits), d.centroid.map(f64::to_bits));
            }
            assert_eq!(
                view.face_storage(),
                [
                    g.faces().len(),
                    0,
                    std::mem::size_of::<OperatorFace3>(),
                    1,
                    g.faces().len()
                ]
            );
            assert_eq!(projected.faces().len(), g.faces().len());
            assert!(projected.face_storage()[1] >= g.faces().len());
            assert_eq!(view.face_storage()[1], 0);
            for i in 0..sites.len() {
                let full = mesh.fit(i, FitOrder3::Quadratic)?;
                let checked = direct.fit_with_rings(i, FitOrder3::Quadratic, |from, row| {
                    assert!(!keep[from]);
                    row.extend_from_slice(mesh.incidences(from));
                    Ok(())
                })?;
                let shared = view.fit_with_rings(i, FitOrder3::Quadratic, |from, row| {
                    row.extend_from_slice(mesh.incidences(from));
                    Ok(())
                })?;
                assert_eq!(shared.fit.coefficients(), full.fit.coefficients());
                assert_eq!(shared.owners, full.owners);
                assert_eq!(checked.owners, full.owners);
                assert_eq!(checked.rings, full.rings);
                assert_eq!(checked.rejected_supports, full.rejected_supports);
                assert_eq!(checked.fit.coefficients(), full.fit.coefficients());
            }
            // Owner zero is always omitted. Counts alone cannot identify
            // duplicate, reversed, foreign or out-of-order sides.
            for fault in 0..5 {
                let result = direct.fit_with_rings(0, FitOrder3::Quadratic, |from, row| {
                    row.extend_from_slice(mesh.incidences(from));
                    match fault {
                        0 => {
                            row.pop();
                        }
                        1 => row[1] = row[0],
                        2 => row[0].1 = !row[0].1,
                        3 => row[0].0 = mesh.faces().len(),
                        _ => row.swap(0, 1),
                    }
                    Ok(())
                });
                assert!(result.is_err());
            }
            assert_eq!(direct.incidence_storage()[4], 0);
            assert_eq!(direct.degree_storage(), 4 * sites.len());
            assert!(sparse.retain_incidences(&keep[1..]).is_err());
            sparse.retain_incidences(&keep)?;
            assert!(sparse.retain_incidences(&keep).is_err());
            for (i, &held) in keep.iter().enumerate() {
                if held {
                    assert_eq!(sparse.incidences(i), mesh.incidences(i));
                }
            }
            assert_eq!(
                sparse.incidence_storage()[0],
                keep.iter().filter(|&&b| b).count()
            );
            assert_eq!(sparse.incidence_storage()[4], 0);
            let fresh = sparse.fit(0, FitOrder3::Quadratic)?;
            let dense = mesh.fit(0, FitOrder3::Quadratic)?;
            assert_eq!(fresh.owners, dense.owners);
            assert_eq!(fresh.fit.coefficients(), dense.fit.coefficients());
            for i in 0..sites.len() {
                assert_eq!(sparse.incidences(i), mesh.incidences(i));
            }
            assert_eq!(sparse.incidence_storage()[4], 1);
            assert_eq!(sparse.incidence_storage()[1], 2 * mesh.faces().len());
        }
        Ok(())
    }
}
