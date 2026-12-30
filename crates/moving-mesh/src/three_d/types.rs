use super::moments::LocalFaceFan;
use galaxy_types::CellId;

pub type Vec3 = [f64; 3];
pub type Tensor3 = [[f64; 3]; 3];

/// Static orthorhombic geometry only. Walls do not supply physical MHD states.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Domain3 {
    pub anchor: Vec3,
    pub width: Vec3,
    pub boundary: Boundary3,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Boundary3 {
    Periodic,
    Bounded,
}

/// Image of a real owner, never another persistent entity.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct Image3(pub [i64; 3]);

impl Image3 {
    pub const ZERO: Self = Self([0; 3]);

    pub fn checked_neg(self) -> Result<Self, GeometryError3> {
        let mut result = [0; 3];
        for (a, value) in result.iter_mut().enumerate() {
            *value = self.0[a]
                .checked_neg()
                .ok_or(GeometryError3::ImageOverflow)?;
        }
        Ok(Self(result))
    }

    pub(crate) fn trajectory(self, left: Self, right: Self) -> Result<Self, GeometryError3> {
        let mut result = [0; 3];
        for (a, value) in result.iter_mut().enumerate() {
            let wide = i128::from(self.0[a]) + i128::from(left.0[a]) - i128::from(right.0[a]);
            *value = i64::try_from(wide).map_err(|_| GeometryError3::ImageOverflow)?;
        }
        Ok(Self(result))
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Generator3 {
    pub id: CellId,
    /// Primary-box position; periodic inputs must already be wrapped.
    pub position: Vec3,
    /// Static chart label; no trajectory is inferred by this builder.
    pub winding: Image3,
}

/// x_min,x_max,y_min,y_max,z_min,z_max, respectively.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct BoundaryPatch3(pub u8);

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum FaceKey3 {
    Interior {
        lo: CellId,
        hi: CellId,
        hi_image: Image3,
    },
    Boundary {
        cell: CellId,
        patch: BoundaryPatch3,
    },
}

/// Allocated monotonically in this process after validation; cannot be forged.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct GeometryEpoch3(pub(crate) u64);

impl GeometryEpoch3 {
    pub const fn value(self) -> u64 {
        self.0
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CellRef3 {
    pub(crate) epoch: GeometryEpoch3,
    pub(crate) index: u32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FaceRef3 {
    pub(crate) epoch: GeometryEpoch3,
    pub(crate) index: u32,
}

impl CellRef3 {
    pub const fn epoch(self) -> GeometryEpoch3 {
        self.epoch
    }
    pub const fn index(self) -> u32 {
        self.index
    }
}

impl FaceRef3 {
    pub const fn epoch(self) -> GeometryEpoch3 {
        self.epoch
    }
    pub const fn index(self) -> u32 {
        self.index
    }
}

#[derive(Clone, Debug)]
pub struct FaceIncidence3 {
    pub face: u32,
    /// +1 for canonical left, -1 for canonical right (including self-images).
    pub sign: i8,
    /// Trajectory image in this owner's chart, not just the neighbour ID.
    pub neighbour: Option<(CellId, Image3)>,
    /// Translation from canonical left-relative polygon to this owner chart.
    pub chart_translation: Vec3,
}

#[derive(Clone, Debug)]
pub struct CellGeometry3 {
    pub generator: Generator3,
    pub volume: f64,
    pub centroid_offset: Vec3,
    // Only the owner has this integral on a linear owner-moment drift.
    // Box it so absent cells have no inline 3-by-3 payload.
    pub(crate) central_second_moment: Option<Box<Tensor3>>,
    pub surface_area: f64,
    pub bounding_radius: f64,
    pub minimum_generator_face_distance: f64,
    /// In an owner-incidence drift, an empty vector denotes an off-rank
    /// cell. Use checked_incidences for operations requiring a closed fan.
    pub incidences: Vec<FaceIncidence3>,
}

impl CellGeometry3 {
    /// Volume-integrated central second moment J, in units of length^5.
    /// Full meshes provide J for every cell. The owner-moment drift
    /// provides it only for cells with a local closed incidence fan.
    /// Divide by the cell volume to obtain the covariance.
    pub fn central_second_moment(&self) -> Result<Tensor3, GeometryError3> {
        self.central_second_moment
            .as_deref()
            .copied()
            .ok_or(GeometryError3::InvalidLocalIndex)
    }

    /// Complete ordered sides, including both sides of any periodic self-face.
    /// No closed three-dimensional cell can have fewer than four sides.
    pub fn checked_incidences(&self) -> Result<&[FaceIncidence3], GeometryError3> {
        if self.incidences.len() < 4 {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        Ok(&self.incidences)
    }
}

#[derive(Clone, Debug)]
pub struct SharedFace3 {
    pub key: FaceKey3,
    pub left: u32,
    pub right: Option<u32>,
    /// Wrapped neighbour image; FaceKey3 separately retains trajectory image.
    pub right_wrapped_image: Image3,
    pub area: f64,
    pub normal: Vec3,
    pub centroid_offset: Vec3,
    pub plane_distance: f64,
    /// Counterclockwise viewed from outside left, relative to left generator.
    /// Fan triangles are (0,k,k+1), k=1..len-2. Only the explicit
    /// incident-polygon drift can omit nonlocal vertices. In that case
    /// this vector is empty and checked_polygon() reports an error.
    pub polygon: Vec<Vec3>,
    /// Only incident and assigned flux faces retain this on a routed drift.
    pub(super) detail: Option<Box<FaceDetails3>>,
}

#[derive(Clone, Debug)]
pub(super) struct FaceDetails3 {
    covariance: Tensor3,
    /// Only incident polygons can require a second chart. Keep its header
    /// with the exact offsets and weights, out of the global surface table.
    local_fan: Option<Box<LocalFaceFan>>,
}

impl FaceDetails3 {
    pub(super) fn drop_fan(&mut self) {
        self.local_fan = None;
    }
}

impl SharedFace3 {
    pub(super) fn details(
        covariance: Tensor3,
        local_fan: Option<LocalFaceFan>,
    ) -> Box<FaceDetails3> {
        Box::new(FaceDetails3 {
            covariance,
            local_fan: local_fan.map(Box::new),
        })
    }

    pub(super) fn local_fan(&self) -> Option<&LocalFaceFan> {
        self.detail.as_ref()?.local_fan.as_deref()
    }

    /// A remote face can provide valid surface metrics without a local fan.
    pub fn checked_polygon(&self) -> Result<&[Vec3], GeometryError3> {
        if self.polygon.len() < 3 {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        Ok(&self.polygon)
    }

    /// Surface-average central second moment (length squared). Full builders
    /// provide it for every face. The routed drift supplies incident faces and
    /// the flux jobs requested by this rank. Other lookups fail explicitly.
    pub fn covariance(&self) -> Result<Tensor3, GeometryError3> {
        self.detail
            .as_ref()
            .map(|detail| detail.covariance)
            .ok_or(GeometryError3::InvalidLocalIndex)
    }

    /// Compare the geometry that all ranks require for closure and stencils.
    pub fn same_surface(&self, other: &Self) -> bool {
        self.key == other.key
            && self.left == other.left
            && self.right == other.right
            && self.right_wrapped_image == other.right_wrapped_image
            && self.area.to_bits() == other.area.to_bits()
            && self.normal.map(f64::to_bits) == other.normal.map(f64::to_bits)
            && self.centroid_offset.map(f64::to_bits) == other.centroid_offset.map(f64::to_bits)
            && self.plane_distance.to_bits() == other.plane_distance.to_bits()
    }

    /// Compare all measurements. Both covariances must be present.
    pub fn same_metrics(&self, other: &Self) -> bool {
        self.same_surface(other)
            && self
                .detail
                .as_ref()
                .zip(other.detail.as_ref())
                .is_some_and(|(x, y)| {
                    x.covariance.map(|r| r.map(f64::to_bits))
                        == y.covariance.map(|r| r.map(f64::to_bits))
                })
    }
}

/// All bisectors incident to one periodic vertex in the canonical left
/// generator's chart. The integer identifies a wrapped periodic image.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct VertexPlane3 {
    pub neighbour: u32,
    pub image: Image3,
}

pub(crate) type FaceVertexSupports3 = Vec<Vec<VertexPlane3>>;

#[derive(Debug)]
pub(crate) struct FaceSupport3 {
    pub planes: FaceVertexSupports3,
}

/// Keep the lifted right-side displacement even on the rank that only
/// owns the left cell. Reconstructing it from a rounded normal can change
/// the last bits of the separation used by the face motion law.
#[derive(Default)]
pub(super) struct LocalSupport3 {
    pub(super) planes: Vec<FaceSupport3>,
    pub(super) translations: Vec<Vec3>,
    /// Maximum residuals after checking the shared polygons on this rank.
    pub(super) shared_closure: Vec3,
}

/// Counts for a distributed irregular endpoint on a mixed clock.
/// The metric bridge sends each canonical face once from the left owner.
/// Publication counts exclude MPI framing and summary and certificate bytes.
#[derive(Clone, Copy, Default, Debug)]
pub struct DriftAssembly3 {
    pub indexed_sites: usize,
    pub owned_cells: usize,
    pub incident_faces: usize,
    pub imported_clips: usize,
    pub certificate_bytes: usize,
    /// Sum of sealed clipping bodies generated by this rank, once per cell.
    pub local_clip_bytes: usize,
    /// Total logical bytes of the cell summaries before routing.
    pub moment_bytes: usize,
    /// Ordered tile reviews, reviewed cells, incoming complete summaries,
    /// incoming incident proofs, nonempty receipts and received bytes.
    pub clip_review: Option<[usize; 6]>,
    /// Number of face planes decoded from the current, image-aware drift
    /// instead of a normal and translation sent by the left owner.
    pub replayed_planes: usize,
    pub published_faces: usize,
    pub published_bytes: usize,
    pub imported_bytes: usize,
    /// Bytes received for cross-rank fan comparisons, including size words.
    pub polygon_check_bytes: usize,
    /// Number of faces for which the rank retained polygon coordinates.
    pub resident_polygons: usize,
    /// For routed covariances only. Counts of resident, sent and received
    /// tensors plus incoming bytes including the all-to-all size words.
    pub flux_moments: Option<[usize; 4]>,
    /// Compact publication capacities. Original patch, additional dense
    /// slots, directory and staged projections, then inline builder bytes
    /// and full slot capacity after assignment, before routing.
    pub publication_storage: Option<[usize; 6]>,
    /// Single-tile byte capacities. All and retained sealed bodies, outer
    /// packet headers, cell-to-block slots, boxed tile, opening digest
    /// object (excluding scratch) and this optional report field.
    pub deferred_publication: Option<[usize; 7]>,
    /// Grouped drift publication counts. Local and imported blocks, then
    /// local and imported faces carrying an explicit plane distance.
    pub metric_blocks: Option<[usize; 4]>,
    /// Nonempty cell lists, live sides, allocated slots and bytes per slot
    /// in the published geometry. Excludes the separate operator adjacency.
    pub incidence_storage: [usize; 4],
    /// For an owner-moment drift, resident second moments and bytes
    /// omitted from this rank's outgoing metric blocks before fan-out.
    pub owner_cell_moments: Option<[usize; 2]>,
    pub wide_retry: bool,
}

/// Opt-in retention of exact supporting planes for derivatives on smooth
/// periodic branches. Ordinary static geometry does not keep this catalog.
pub struct SupportedGeometry3 {
    pub(crate) geometry: ValidatedGeometry3,
    pub(crate) support: Vec<FaceSupport3>,
    // Sorted global face indices for incident-only support. A complete
    // geometry still supplies the metric rows used by the global screen.
    pub(crate) support_ordinals: Option<std::sync::Arc<[usize]>>,
    /// Faces of the own cells of one peer in ascending order. The other faces
    /// have neither polygon nor supports. `None` if all faces have them.
    pub(crate) own_faces: Option<std::sync::Arc<[usize]>>,
    pub(crate) cartesian_product: bool,
}
impl SupportedGeometry3 {
    /// Whether this geometry was built using the exact periodic product inventory.
    pub fn is_cartesian_product(&self) -> bool {
        self.cartesian_product
    }

    pub fn geometry(&self) -> &ValidatedGeometry3 {
        &self.geometry
    }
    pub fn vertex_supports(&self, face: FaceRef3) -> Result<&[Vec<VertexPlane3>], GeometryError3> {
        self.geometry.face(face)?;
        let slot = self.support_slot(face.index() as usize)?;
        let planes = &self.support[slot].planes;
        if planes.is_empty() {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        Ok(planes)
    }

    /// The only faces with polygon and supports if peers divided them.
    pub fn own_faces(&self) -> Option<&[usize]> {
        self.own_faces.as_deref()
    }

    /// The exact planes of a restricted epoch exist only on these faces.
    /// None denotes a complete catalogue. An idle rank has Some(&[]).
    pub fn support_ordinals(&self) -> Option<&[usize]> {
        self.support_ordinals.as_deref()
    }

    pub fn stored_supports(&self) -> usize {
        self.support.len()
    }

    /// Counts of stored faces, vertices and incident bisectors, including
    /// repeated bisectors when two vertices share a supporting plane.
    pub fn support_counts(&self) -> (usize, usize, usize) {
        let vertices = self.support.iter().map(|s| s.planes.len()).sum();
        let planes = self
            .support
            .iter()
            .flat_map(|s| s.planes.iter())
            .map(Vec::len)
            .sum();
        (self.stored_supports(), vertices, planes)
    }

    fn support_slot(&self, face: usize) -> Result<usize, GeometryError3> {
        match self.support_ordinals() {
            None => Ok(face),
            Some(indices) => indices
                .binary_search(&face)
                .map_err(|_| GeometryError3::InvalidLocalIndex),
        }
    }

    /// Compare complete per-vertex supports in each face's continuous lift.
    /// A periodic recenter can change the stored wrapped image and which
    /// polygon corner is first, while the supporting planes keep their IDs.
    /// With divided faces the answer holds for the own faces only.
    pub fn same_periodic_vertex_supports(&self, next: &Self) -> Result<bool, GeometryError3> {
        if self.support_ordinals.is_some() || next.support_ordinals.is_some() {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        match (self.own_faces(), next.own_faces()) {
            (None, None) => self.matches_supports(next, 0..self.geometry.face_count()),
            (Some(own), None) | (None, Some(own)) => {
                self.matches_supports(next, own.iter().copied())
            }
            (Some(old), Some(new)) => {
                Ok(old == new && self.matches_supports(next, old.iter().copied())?)
            }
        }
    }

    /// Check every local face against a complete parent in its continuous
    /// periodic lift. The supplied indices must match the independent face
    /// routing exactly. The caller must agree the result across all ranks.
    pub fn same_incident_vertex_supports(
        &self,
        next: &Self,
        incident: &[usize],
    ) -> Result<bool, GeometryError3> {
        if self.support_ordinals.is_some() || next.support_ordinals() != Some(incident) {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        self.matches_supports(next, incident.iter().copied())
    }

    fn matches_supports(
        &self,
        next: &Self,
        faces: impl Iterator<Item = usize>,
    ) -> Result<bool, GeometryError3> {
        let old = &self.geometry;
        let new = &next.geometry;
        if old.domain.boundary != Boundary3::Periodic || old.domain != new.domain {
            return Err(GeometryError3::InvalidDomain);
        }
        if old
            .cells
            .iter()
            .map(|c| c.generator.id)
            .ne(new.cells.iter().map(|c| c.generator.id))
            || old.face_keys().ne(new.face_keys())
        {
            return Ok(false);
        }
        for i in faces {
            if self.lifted_vertex_supports(i, old.local_face(i)?)?
                != next.lifted_vertex_supports(i, new.local_face(i)?)?
            {
                return Ok(false);
            }
        }
        Ok(true)
    }

    /// Sorted vertices of one periodic face, each represented by the full
    /// multiset of supporting bisectors in the continuous trajectory chart.
    /// The reference must belong to this epoch and be resident on this rank.
    pub fn periodic_vertex_supports(
        &self,
        face: FaceRef3,
    ) -> Result<Vec<LiftedVertexSupport3>, GeometryError3> {
        if self.geometry.domain.boundary != Boundary3::Periodic {
            return Err(GeometryError3::InvalidDomain);
        }
        let f = self.geometry.face(face)?;
        self.lifted_vertex_supports(face.index() as usize, f)
    }

    fn lifted_vertex_supports(
        &self,
        index: usize,
        face: &SharedFace3,
    ) -> Result<Vec<LiftedVertexSupport3>, GeometryError3> {
        let sites = &self.geometry.cells;
        let left = sites[face.left as usize].generator.winding;
        let mut vertices = Vec::with_capacity(face.polygon.len());
        for support in &self.support[self.support_slot(index)?].planes {
            let mut keys = Vec::with_capacity(support.len());
            for plane in support {
                let other = sites[plane.neighbour as usize].generator;
                keys.push((other.id, plane.image.trajectory(left, other.winding)?));
            }
            keys.sort_unstable();
            vertices.push(keys);
        }
        vertices.sort_unstable();
        Ok(vertices)
    }
}

/// Persistent neighbours and trajectory images of one supported vertex.
pub type LiftedVertexSupport3 = Vec<(CellId, Image3)>;

#[derive(Clone, Debug, Default)]
pub struct GeometryQuality3 {
    pub relative_volume_closure: f64,
    pub maximum_normal_closure: f64,
    pub maximum_affine_closure: f64,
    pub maximum_centroid_closure: f64,
    pub certified_contact_planes: usize,
    pub clipping_planes: usize,
    pub predicate_operations: usize,
}

/// Only the oracle/validator can construct this immutable view.
#[derive(Clone, Debug)]
pub struct ValidatedGeometry3 {
    pub(crate) epoch: GeometryEpoch3,
    pub(crate) domain: Domain3,
    pub(crate) cells: Vec<CellGeometry3>,
    pub(crate) faces: Vec<SharedFace3>,
    pub(super) routing: Option<Box<super::routed_faces::Directory>>,
    pub(crate) quality: GeometryQuality3,
    /// Present if the faces are only those of the cells near one peer.
    pub(crate) near: Option<Near3>,
}

/// The part of a mesh whose faces one peer keeps. All cells keep their
/// measures. Only the near cells have faces, and those have all of them.
#[derive(Clone, Debug)]
pub struct Near3 {
    pub(crate) cells: std::sync::Arc<[bool]>,
    pub(crate) own: std::ops::Range<usize>,
    pub(crate) all_faces: usize,
}

impl Near3 {
    /// Whether each cell of the mesh has its faces here.
    pub fn cells(&self) -> &[bool] {
        &self.cells
    }
    /// The cells of this peer. The other near cells touch one of them.
    pub fn own(&self) -> std::ops::Range<usize> {
        self.own.clone()
    }
    /// Number of faces of the complete mesh.
    pub fn all_faces(&self) -> usize {
        self.all_faces
    }
}

impl ValidatedGeometry3 {
    pub fn epoch(&self) -> GeometryEpoch3 {
        self.epoch
    }
    pub fn domain(&self) -> Domain3 {
        self.domain
    }
    pub fn cells(&self) -> &[CellGeometry3] {
        &self.cells
    }
    /// The near cells of a peer, or `None` if all faces of the mesh are here.
    pub fn near(&self) -> Option<&Near3> {
        self.near.as_ref()
    }
    /// Whether a process that keeps only near faces has face `index` at one of
    /// its own cells. Other processes have all faces.
    pub fn is_own_face(&self, index: usize) -> bool {
        self.near
            .as_ref()
            .is_none_or(|near| self.face_touches(index, &near.own))
    }
    /// Whether face `index` belongs to one of the given cells.
    pub fn face_touches(&self, index: usize, cells: &std::ops::Range<usize>) -> bool {
        let inside = |i: u32| cells.contains(&(i as usize));
        let face = &self.faces[index];
        inside(face.left) || face.right.is_some_and(inside)
    }
    /// Whether this process counts face `index`, so that all processes together
    /// count every face once.
    pub fn counts_face(&self, index: usize) -> bool {
        let left = self.faces[index].left as usize;
        self.near
            .as_ref()
            .is_none_or(|near| near.own.contains(&left))
    }
    /// Face count, full-record capacity, bytes per slot, tensor and exact
    /// fan counts, heap bytes per tensor and fan descriptor, allocated
    /// polygon bytes and exact-chart array bytes. Excludes allocator overhead.
    pub fn surface_storage(&self) -> [usize; 9] {
        let mut tensors = 0;
        let mut fans = 0;
        let mut polygons = 0;
        let mut chart_arrays = 0;
        for face in &self.faces {
            tensors += usize::from(face.detail.is_some());
            polygons += face.polygon.capacity() * size_of::<Vec3>();
            if let Some(fan) = face.local_fan() {
                fans += 1;
                chart_arrays += std::mem::size_of_val(&*fan.offsets)
                    + std::mem::size_of_val(&*fan.triangle_areas);
            }
        }
        [
            self.face_count(),
            self.faces.capacity(),
            size_of::<SharedFace3>(),
            tensors,
            fans,
            size_of::<FaceDetails3>(),
            size_of::<LocalFaceFan>(),
            polygons,
            chart_arrays,
        ]
    }
    pub fn quality(&self) -> &GeometryQuality3 {
        &self.quality
    }

    pub fn cell_by_id(&self, id: CellId) -> Option<CellRef3> {
        self.cells
            .binary_search_by_key(&id, |cell| cell.generator.id)
            .ok()
            .map(|index| CellRef3 {
                epoch: self.epoch,
                index: index as u32,
            })
    }

    pub fn cell_ref(&self, index: usize) -> Result<CellRef3, GeometryError3> {
        if index >= self.cells.len() {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        Ok(CellRef3 {
            epoch: self.epoch,
            index: index as u32,
        })
    }

    pub fn face_ref(&self, index: usize) -> Result<FaceRef3, GeometryError3> {
        if index >= self.face_count() {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        Ok(FaceRef3 {
            epoch: self.epoch,
            index: index as u32,
        })
    }

    pub fn cell(&self, reference: CellRef3) -> Result<&CellGeometry3, GeometryError3> {
        if reference.epoch != self.epoch {
            return Err(GeometryError3::EpochMismatch);
        }
        self.cells
            .get(reference.index as usize)
            .ok_or(GeometryError3::InvalidLocalIndex)
    }

    pub fn face(&self, reference: FaceRef3) -> Result<&SharedFace3, GeometryError3> {
        if reference.epoch != self.epoch {
            return Err(GeometryError3::EpochMismatch);
        }
        let j = reference.index as usize;
        self.local_face(j)
            .or_else(|_| self.faces().get(j).ok_or(GeometryError3::InvalidLocalIndex))
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum GeometryError3 {
    InvalidDomain,
    EmptyCatalog,
    TooManyGenerators {
        count: usize,
        limit: usize,
    },
    NonFiniteGenerator {
        id: CellId,
    },
    GeneratorOutside {
        id: CellId,
    },
    DuplicateId {
        id: CellId,
    },
    CoincidentGenerators {
        first: CellId,
        second: CellId,
    },
    BoundedWinding {
        id: CellId,
    },
    ImageOverflow,
    ResourceLimit(&'static str),
    SingularIntersection,
    InvalidTopology(&'static str),
    Unrepresentable(&'static str),
    UncertainMetric {
        quantity: &'static str,
        value: f64,
        separation_bound: f64,
    },
    NumericalValidation {
        quantity: &'static str,
        residual: f64,
    },
    FaceMismatch {
        key: FaceKey3,
    },
    EpochExhausted,
    EpochMismatch,
    InvalidLocalIndex,
}

impl std::fmt::Display for GeometryError3 {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "3D geometry rejected: {self:?}")
    }
}

impl std::error::Error for GeometryError3 {}

/// Per-rank geometry counters for one successful build, including retries.
/// Bytes are application payloads. Runtime and allocator overhead are separate.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct OwnedGeometryStats3 {
    pub owned: usize,
    pub ghosts: usize,
    pub produced_faces: usize,
    pub peak_sites: usize,
    pub peak_measures: usize,
    pub retained_bytes: usize,
    /// Sum of component maxima, including the clip estimate. Excludes
    /// runtime and transport copies. A live parent has separate counters.
    pub temporary_bytes: usize,
    pub peak_index_bytes: usize,
    pub peak_exchange_bytes: usize,
    /// Logical side payload estimate using the largest observed row sizes.
    pub peak_clip_bytes: usize,
    pub peak_staging_bytes: usize,
    /// Sealed site, side, face and measure packets. Excludes control traffic.
    pub sent_bytes: usize,
    pub received_bytes: usize,
    pub site_sent_bytes: usize,
    pub site_received_bytes: usize,
    pub rounds: usize,
    /// Full-catalogue fallbacks. The strict owned builder refuses these.
    pub fallbacks: usize,
}

/// A position in one rank's ID-sorted cell table. Periodic copies use the
/// same slot. A fresh generation is required even for a rejected trial.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct OwnedSlot3 {
    epoch: GeometryEpoch3,
    pub generation: u64,
    pub rank: usize,
    pub index: usize,
    pub image: Image3,
}

/// One rank's periodic geometry. Endpoints and vertex planes index `cells`.
/// Only owned cells have incidence fans. Face keys use persistent identifiers
/// and trajectory images, independent of the current rank and local order.
pub struct OwnedGeometry3 {
    pub(super) epoch: GeometryEpoch3,
    pub(super) certificate: [u8; 32],
    pub(super) domain: Domain3,
    pub(super) rank: usize,
    pub(super) generation: u64,
    pub(super) owners: Vec<usize>,
    pub(super) cells: Vec<CellGeometry3>,
    pub(super) faces: Vec<SharedFace3>,
    pub(super) support: Vec<FaceSupport3>,
    pub(super) stats: OwnedGeometryStats3,
}

impl OwnedGeometry3 {
    pub fn domain(&self) -> Domain3 {
        self.domain
    }
    pub fn generation(&self) -> u64 {
        self.generation
    }
    pub fn stats(&self) -> OwnedGeometryStats3 {
        self.stats
    }
    pub fn cells(&self) -> &[CellGeometry3] {
        &self.cells
    }
    pub fn owners(&self) -> &[usize] {
        &self.owners
    }
    pub fn faces(&self) -> &[SharedFace3] {
        &self.faces
    }
    pub fn owned_cells(&self) -> impl Iterator<Item = (usize, &CellGeometry3)> {
        self.cells
            .iter()
            .enumerate()
            .filter(|(i, _)| self.owners[*i] == self.rank)
    }
    /// The lower-ID endpoint owns the shared face, including self-images.
    pub fn produced_faces(&self) -> impl Iterator<Item = &SharedFace3> {
        self.faces
            .iter()
            .filter(|f| self.owners[f.left as usize] == self.rank)
    }
    pub fn vertex_supports(&self, face: usize) -> Result<&[Vec<VertexPlane3>], GeometryError3> {
        self.support
            .get(face)
            .map(|p| p.planes.as_slice())
            .ok_or(GeometryError3::InvalidLocalIndex)
    }
    pub fn slot(&self, id: CellId, image: Image3) -> Option<OwnedSlot3> {
        let index = self
            .cells
            .binary_search_by_key(&id, |c| c.generator.id)
            .ok()?;
        Some(OwnedSlot3 {
            epoch: self.epoch,
            generation: self.generation,
            rank: self.rank,
            index,
            image,
        })
    }
    pub fn cell(&self, slot: OwnedSlot3) -> Result<&CellGeometry3, GeometryError3> {
        if slot.epoch != self.epoch || slot.generation != self.generation || slot.rank != self.rank
        {
            return Err(GeometryError3::EpochMismatch);
        }
        self.cells
            .get(slot.index)
            .ok_or(GeometryError3::InvalidLocalIndex)
    }
}
