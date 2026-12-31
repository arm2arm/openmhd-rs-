//! Exact-bit restart of an accepted single-process, smooth periodic MHD state.
use super::*;
mod owned;
use crate::general::{Simulation, checkpoint::executable_fingerprint};
use mhd_io::{Decoder, Encoder};
use moving_mesh::parallel::partition::EntityId;
pub use owned::{ParentAssembly3, ParentWork3};
use std::path::Path;

// A separate public format discriminator from all 2.5D restart versions.
const FORMAT: u64 = 0x4d32_4333_0000_0001;
const LOW_DISSIPATION_POINT_FORMAT: u64 = 0x4d32_4333_0000_0002;
const PERIODIC_METRIC_FORMAT: u64 = 0x4d32_4333_0000_0003;
const QUADRATIC_CELL_AVERAGES_FORMAT: u64 = 0x4d32_4333_0000_0004;
const COMPACT_CELL_AVERAGES_FORMAT: u64 = 0x4d32_4333_0000_0005;
const BLENDED_CELL_AVERAGES_FORMAT: u64 = 0x4d32_4333_0000_0006;
const WIDE_CENTER_COMPACT_JUMP_FORMAT: u64 = 0x4d32_4333_0000_0007;
const REFINED_CORRECTION_FORMAT: u64 = 0x4d32_4333_0000_0008;
const PERIODIC_CUBIC_FORMAT: u64 = 0x4d32_4333_0000_0009;
const DIRECTIONAL_UPWIND_FORMAT: u64 = 0x4d32_4333_0000_000a;
const MESH_SCALED_RESIDUAL_FORMAT: u64 = 0x4d32_4333_0000_000b;
const SPLIT_TRANSLATED_METRIC_FORMAT: u64 = 0x4d32_4333_0000_000c;
const SPLIT_RESOLVED_FACES_METRIC_FORMAT: u64 = 0x4d32_4333_0000_000d;
const SPLIT_RESOLVED_LIMITERS_METRIC_FORMAT: u64 = 0x4d32_4333_0000_000e;
const COMPACT_HLLD_FORMAT: u64 = 0x4d32_4333_0000_000f;
const CARTESIAN_ADAPTIVE_HLLD_FORMAT: u64 = 0x4d32_4333_0000_0010;
const CARTESIAN_COLD_HLLD_FORMAT: u64 = 0x4d32_4333_0000_0011;
const CARTESIAN_RESOLVED_HLLD_FORMAT: u64 = 0x4d32_4333_0000_0012;
const CARTESIAN_GUIDE_HLLD_FORMAT: u64 = 0x4d32_4333_0000_0013;
const CARTESIAN_SLIP_HLLD_FORMAT: u64 = 0x4d32_4333_0000_0014;
const CARTESIAN_CENTERED_HLLD_FORMAT: u64 = 0x4d32_4333_0000_0015;
const CARTESIAN_DRIFT_HLLD_FORMAT: u64 = 0x4d32_4333_0000_0016;
const PERIODIC_WIDE_CUBIC_FORMAT: u64 = 0x4d32_4333_0000_0017;
const PERIODIC_COMPACT_METRIC_FORMAT: u64 = 0x4d32_4333_0000_0018;
const SPLIT_COMPACT_METRIC_FORMAT: u64 = 0x4d32_4333_0000_0019;
const MESH_SCALED_ONE_PASS_FORMAT: u64 = 0x4d32_4333_0000_001a;
const MESH_SCALED_LATTICE_FORMAT: u64 = 0x4d32_4333_0000_001b;
/// A complete image in one of the formats above and the earlier projections.
const EARLIER_PROJECTIONS_FORMAT: u64 = 0x4d32_4333_0000_001c;
const RECTANGULAR_RESIDUAL_FORMAT: u64 = 0x4d32_4333_0000_001e;
const LONGEST_SIDE_RESIDUAL_FORMAT: u64 = 0x4d32_4333_0000_001d;
const PRODUCT_HLLD_FORMAT: u64 = 0x4d32_4333_0000_001f;
pub(super) const RECORD_BYTES: usize = 20 * 8;

/// The small, common sections of an accepted native image. Metadata
/// belongs to the output request, not the saved clock or the MPI layout.
pub(super) struct ParentHeader {
    format: u64,
    prefix: Vec<u8>,
    globals: Vec<u8>,
    witness: [u8; 32],
}

impl ParentHeader {
    pub(super) fn image(&self, metadata: &[u8], records: &[u8]) -> Vec<u8> {
        let mut payload = self.prefix.clone();
        let mut w = Encoder::new();
        w.bytes(metadata);
        payload.extend(w.finish());
        payload.extend_from_slice(&self.globals);
        payload.extend_from_slice(records);
        let mut w = Encoder::new();
        w.bytes(&self.witness);
        payload.extend(w.finish());
        mhd_io::seal(self.format, &payload)
    }
}

const CELL_AVERAGE_FORMATS: [(u64, FaceReconstruction3); 13] = [
    (PRODUCT_HLLD_FORMAT, FaceReconstruction3::ProductHlld),
    (
        QUADRATIC_CELL_AVERAGES_FORMAT,
        FaceReconstruction3::QuadraticCellAverages,
    ),
    (
        COMPACT_CELL_AVERAGES_FORMAT,
        FaceReconstruction3::CompactCellAverages,
    ),
    (
        COMPACT_HLLD_FORMAT,
        FaceReconstruction3::CompactCellAveragesHlld,
    ),
    (
        CARTESIAN_ADAPTIVE_HLLD_FORMAT,
        FaceReconstruction3::CartesianAdaptiveHlld,
    ),
    (
        CARTESIAN_COLD_HLLD_FORMAT,
        FaceReconstruction3::CartesianColdHlld,
    ),
    (
        CARTESIAN_RESOLVED_HLLD_FORMAT,
        FaceReconstruction3::CartesianResolvedHlld,
    ),
    (
        CARTESIAN_GUIDE_HLLD_FORMAT,
        FaceReconstruction3::CartesianGuideHlld,
    ),
    (
        CARTESIAN_SLIP_HLLD_FORMAT,
        FaceReconstruction3::CartesianSlipHlld,
    ),
    (
        CARTESIAN_CENTERED_HLLD_FORMAT,
        FaceReconstruction3::CartesianCenteredHlld,
    ),
    (
        CARTESIAN_DRIFT_HLLD_FORMAT,
        FaceReconstruction3::CartesianDriftHlld,
    ),
    (
        BLENDED_CELL_AVERAGES_FORMAT,
        FaceReconstruction3::BlendedCellAverages,
    ),
    (
        WIDE_CENTER_COMPACT_JUMP_FORMAT,
        FaceReconstruction3::WideCenterCompactJump,
    ),
];

fn cell_average_format(face: FaceReconstruction3) -> Option<u64> {
    CELL_AVERAGE_FORMATS
        .into_iter()
        .find_map(|(format, candidate)| (face == candidate).then_some(format))
}

fn get_face(reader: &mut Decoder<'_>) -> Result<FaceReconstruction3> {
    let format = reader.u64()?;
    if format == FORMAT {
        return Ok(FaceReconstruction3::LimitedLinear);
    }
    CELL_AVERAGE_FORMATS
        .into_iter()
        .find_map(|(candidate, face)| (format == candidate).then_some(face))
        .ok_or_else(|| "invalid checkpoint face reconstruction".into())
}

fn put_image(w: &mut Encoder, image: Image3) {
    for n in image.0 {
        w.u64(n as u64);
    }
}
fn get_image(r: &mut Decoder<'_>) -> Result<Image3> {
    Ok(Image3([r.u64()? as i64, r.u64()? as i64, r.u64()? as i64]))
}

fn get_induction(r: &mut Decoder<'_>) -> Result<InductionTransport3> {
    match r.u64()? {
        0 => Ok(InductionTransport3::LinearUpwind),
        1 => Ok(InductionTransport3::LowDissipationPoint),
        _ => Err("invalid checkpoint induction transport".into()),
    }
}

fn magnetic_format(method: MagneticReconstruction3) -> u64 {
    match method {
        MagneticReconstruction3::Topological => FORMAT,
        MagneticReconstruction3::PeriodicMetric => PERIODIC_METRIC_FORMAT,
        MagneticReconstruction3::PeriodicMetricCompact => PERIODIC_COMPACT_METRIC_FORMAT,
        MagneticReconstruction3::PeriodicMetricCubic => PERIODIC_CUBIC_FORMAT,
        MagneticReconstruction3::PeriodicMetricCubicWide => PERIODIC_WIDE_CUBIC_FORMAT,
    }
}

fn get_full_magnetic(reader: &mut Decoder<'_>) -> Result<MagneticReconstruction3> {
    match reader.u64()? {
        FORMAT => Ok(MagneticReconstruction3::Topological),
        PERIODIC_METRIC_FORMAT => Ok(MagneticReconstruction3::PeriodicMetric),
        PERIODIC_COMPACT_METRIC_FORMAT => Ok(MagneticReconstruction3::PeriodicMetricCompact),
        PERIODIC_CUBIC_FORMAT => Ok(MagneticReconstruction3::PeriodicMetricCubic),
        PERIODIC_WIDE_CUBIC_FORMAT => Ok(MagneticReconstruction3::PeriodicMetricCubicWide),
        _ => Err("invalid checkpoint magnetic reconstruction".into()),
    }
}

fn get_face_methods(
    reader: &mut Decoder<'_>,
    face: FaceReconstruction3,
    correction: InductionCorrection3,
) -> Result<CoupledMethods3> {
    let magnetic = match reader.u64()? {
        0 => MagneticReconstruction3::Topological,
        1 => MagneticReconstruction3::PeriodicMetric,
        _ => return Err("invalid checkpoint magnetic reconstruction".into()),
    };
    Ok(CoupledMethods3 {
        induction: get_induction(reader)?,
        magnetic,
        face,
        correction,
    })
}

/// A stored state for measurement only. It may come from another build, so it
/// gives no way to take a step or to write a checkpoint.
pub struct StoredState3 {
    state: PeriodicMhd3,
    /// Source and executable digests of the build that wrote the state.
    pub writer: [[u8; 32]; 2],
    pub metadata: Vec<u8>,
}

impl StoredState3 {
    pub fn time(&self) -> f64 {
        self.state.time
    }
    pub fn geometry(&self) -> &ValidatedGeometry3 {
        self.state.geometry()
    }
    pub fn field(&self) -> &[Vec3] {
        self.state.field()
    }
    pub fn cells(&self) -> &[CellState3] {
        self.state.cells()
    }
}

/// Fully parsed before any communicator enters geometry construction.
struct DecodedParent {
    domain: Domain3,
    sites: Vec<Generator3>,
    velocity: BTreeMap<CellId, Vec3>,
    translation: Option<Vec3>,
    model: Model3,
    methods: CoupledMethods3,
    saved: Continuation,
    states: BTreeMap<CellId, CellState3>,
    metadata: Vec<u8>,
    expected: [u8; 32],
    writer: [[u8; 32]; 2],
}

impl PeriodicMhd3 {
    // The reader reconstructs these quantities at a new geometry epoch before
    // comparing them. Transient epoch numbers are intentionally absent.
    // Peers with near faces call this together.
    pub(super) fn derived_witness(&self) -> [u8; 32] {
        if self.geometry().near().is_some() {
            return self.joined_witness().expect("the fluxes of all peers");
        }
        let mut w = self.witness_header();
        for i in 0..self.closure.b.len() {
            self.write_witness_cell(&mut w, i);
        }
        for (&key, flux) in &self.staged.face_flux {
            Self::write_witness_flux(&mut w, key, flux);
        }
        mhd_io::digest(&[&w.finish()])
    }

    /// Faces follow the order of their left cells, and each process has the
    /// next range of these. It sends their fluxes when all before are read.
    fn joined_witness(&self) -> Result<[u8; 32]> {
        use moving_mesh::parallel::peers;
        const ROW: usize = 8 + 3 + 8;
        let peers = peers::current().ok_or("near faces without peers")?;
        let geometry = self.geometry();
        let mut witness = self.start_flux_witness();
        for rank in 0..peers.size() {
            let mut message = Vec::new();
            for (j, key) in geometry.face_keys().enumerate() {
                if rank != peers.rank() || !geometry.counts_face(j) {
                    continue;
                }
                let FaceKey3::Interior { lo, hi, hi_image } = key else {
                    return Err("nonperiodic face".into());
                };
                for id in [lo, hi] {
                    for word in [id.entity().namespace(), id.entity().counter()] {
                        message.extend([word >> 32, word & 0xffff_ffff].map(|half| half as f64));
                    }
                }
                message.extend(hi_image.0.map(|shift| shift as f64));
                message.extend(self.staged.face_flux.get(&key).ok_or("missing face flux")?);
            }
            for message in peers::share(&*peers, message)? {
                for row in message.as_chunks::<ROW>().0 {
                    let word = |k: usize| (row[k] as u64) << 32 | row[k + 1] as u64;
                    let id = |k| CellId::new(EntityId::new(word(k), word(k + 2)));
                    let key = FaceKey3::Interior {
                        lo: id(0),
                        hi: id(4),
                        hi_image: Image3([row[8], row[9], row[10]].map(|shift| shift as i64)),
                    };
                    let flux = std::array::from_fn(|k| row[11 + k]);
                    witness.append(|w| Self::write_witness_flux(w, key, &flux));
                }
            }
        }
        Ok(witness.finish())
    }

    // At a Lloyd close the writer receives ordered cell and face intervals.
    // Keep the dense reader above as an independent byte-for-byte check.
    pub(super) fn start_cell_witness(&self) -> mhd_io::RowDigest {
        mhd_io::RowDigest::new(&[&self.witness_header().finish()])
    }

    pub(super) fn start_flux_witness(&self) -> mhd_io::RowDigest {
        let mut rows = self.start_cell_witness();
        for i in 0..self.closure.b.len() {
            rows.append(|w| self.write_witness_cell(w, i));
        }
        rows
    }

    fn witness_header(&self) -> Encoder {
        let mut w = Encoder::new();
        match self.methods.face {
            FaceReconstruction3::LimitedLinearResolvedFaces => {
                w.u64(SPLIT_RESOLVED_FACES_METRIC_FORMAT)
            }
            FaceReconstruction3::LimitedLinearResolvedLimiters => {
                w.u64(SPLIT_RESOLVED_LIMITERS_METRIC_FORMAT)
            }
            _ => {}
        }
        match self.methods.induction {
            InductionTransport3::LinearUpwind => {}
            InductionTransport3::LowDissipationPoint => w.u64(LOW_DISSIPATION_POINT_FORMAT),
            InductionTransport3::DirectionalUpwind => w.u64(DIRECTIONAL_UPWIND_FORMAT),
        }
        let format = magnetic_format(self.methods.magnetic);
        if format != FORMAT {
            w.u64(format);
            w.u64(match self.epoch.magnetic.rates.departure_side() {
                None => 0,
                Some(DepartureSide3::Future) => 1,
                Some(DepartureSide3::Past) => 2,
            });
        }
        if let Some(format) = cell_average_format(self.methods.face) {
            w.u64(format);
            w.usize(self.staged.face_reconstruction_fallbacks);
        }
        match self.methods.correction {
            InductionCorrection3::Screened => {}
            InductionCorrection3::RefineResidual => w.u64(REFINED_CORRECTION_FORMAT),
            InductionCorrection3::MeshScaledResidual => w.u64(MESH_SCALED_RESIDUAL_FORMAT),
            InductionCorrection3::LongestSideResidual => w.u64(LONGEST_SIDE_RESIDUAL_FORMAT),
            InductionCorrection3::RectangularResidual => w.u64(RECTANGULAR_RESIDUAL_FORMAT),
            InductionCorrection3::MeshScaledResidualOnePass => w.u64(MESH_SCALED_ONE_PASS_FORMAT),
            InductionCorrection3::MeshScaledResidualLattice => w.u64(MESH_SCALED_LATTICE_FORMAT),
        }
        w.bytes(
            &self
                .epoch
                .magnetic
                .rates
                .cells_and_faces()
                .trajectory_digest(),
        );
        w.usize(self.closure.auxiliary.intervals());
        w.floats(&self.closure.bulk);
        w.float(self.staged.timestep_limit);
        w
    }

    fn write_witness_cell(&self, w: &mut Encoder, i: usize) {
        w.floats(&self.closure.b[i]);
        w.floats(&self.staged.raw[i]);
        w.float(self.staged.chi[i]);
        w.floats(&self.staged.defect[i]);
    }

    pub(super) fn write_witness_flux(w: &mut Encoder, key: FaceKey3, flux: &[f64; 8]) {
        let FaceKey3::Interior { lo, hi, hi_image } = key else {
            unreachable!("periodic face")
        };
        for id in [lo, hi] {
            w.u64(id.entity().namespace());
            w.u64(id.entity().counter());
        }
        put_image(w, hi_image);
        w.floats(flux);
    }

    /// Save the last accepted state and opaque caller metadata. The SHA-256
    /// envelope covers the case data, executable identity and rebuild witness.
    pub fn checkpoint_bytes(&self, metadata: &[u8]) -> Result<Vec<u8>> {
        if self.dual.is_some() {
            return Err("dual-energy states have no checkpoint format".into());
        }
        let image = self.local_parent_checkpoint(metadata)?;
        parallel::profile::metric("tmp.full.parent_image", parallel::profile::capacity(&image));
        let Some(earlier) = &self.earlier else {
            return Ok(image);
        };
        let mut w = Encoder::new();
        w.bytes(&image);
        w.usize(earlier.0.len());
        for v in earlier.0.iter().flat_map(|parts| parts.iter()).flatten() {
            w.floats(v);
        }
        let payload = w.finish();
        parallel::profile::metric(
            "tmp.full.reuse_payload",
            parallel::profile::capacity(&payload),
        );
        Ok(mhd_io::seal(EARLIER_PROJECTIONS_FORMAT, &payload))
    }

    fn get_earlier(r: &mut Decoder<'_>, cells: usize) -> Result<projection::Earlier> {
        let count = r.usize()?;
        if count > projection::Earlier::DEPTH {
            return Err("too many earlier projections in a checkpoint".into());
        }
        let mut part = || -> Result<Vec<Vec3>> {
            let values: Vec<Vec3> = (0..cells)
                .map(|_| r.floats())
                .collect::<std::result::Result<_, _>>()?;
            if !values.as_flattened().iter().all(|v| v.is_finite()) {
                return Err("nonfinite earlier projection in a checkpoint".into());
            }
            Ok(values)
        };
        let parts = (0..count).map(|_| Ok(Arc::new([part()?, part()?])));
        Ok(projection::Earlier(parts.collect::<Result<_>>()?))
    }

    // The local checkpoint's outer format supplies the dynamic entropy and
    // original budget correction in addition to this shared parent body.
    pub(super) fn local_parent_checkpoint(&self, metadata: &[u8]) -> Result<Vec<u8>> {
        let (header, records) = self.parent_sections()?;
        Ok(header.image(metadata, &records))
    }

    pub(super) fn parent_sections(&self) -> Result<(ParentHeader, Vec<u8>)> {
        self.parent_sections_with_witness(self.derived_witness())
    }

    // Only the immutable accepted Lloyd parent can supply a prior witness.
    // The restart reader always recomputes it from the rebuilt full stage.
    pub(super) fn parent_sections_with_witness(
        &self,
        witness: [u8; 32],
    ) -> Result<(ParentHeader, Vec<u8>)> {
        if self.state.len() != self.geometry().cells().len() {
            return Err("native checkpoint requires all gas rows".into());
        }
        let header = self.parent_header(witness)?;
        let records = self.parent_records(0..self.state.len())?;
        parallel::profile::metric(
            "tmp.full.checkpoint_records",
            parallel::profile::capacity(&records),
        );
        Ok((header, records))
    }

    pub(super) fn parent_header(&self, witness: [u8; 32]) -> Result<ParentHeader> {
        let mut w = Encoder::new();
        let metric = self.methods.magnetic == MagneticReconstruction3::PeriodicMetric;
        let low_dissipation = self.methods.induction == InductionTransport3::LowDissipationPoint;
        let face_format = cell_average_format(self.methods.face);
        let refine = self.methods.correction == InductionCorrection3::RefineResidual;
        let format = if let Some(translation) = self.epoch.translation {
            w.floats(&translation);
            match self.methods.face {
                _ if self.methods == SPLIT_COMPACT_METRIC => SPLIT_COMPACT_METRIC_FORMAT,
                FaceReconstruction3::LimitedLinearResolvedFaces => {
                    SPLIT_RESOLVED_FACES_METRIC_FORMAT
                }
                FaceReconstruction3::LimitedLinearResolvedLimiters => {
                    SPLIT_RESOLVED_LIMITERS_METRIC_FORMAT
                }
                _ => SPLIT_TRANSLATED_METRIC_FORMAT,
            }
        } else if self.methods.correction.mesh_scaled() {
            w.u64(face_format.unwrap_or(FORMAT));
            w.u64(magnetic_format(self.methods.magnetic));
            w.u64(match self.methods.induction {
                InductionTransport3::LinearUpwind => 0,
                InductionTransport3::LowDissipationPoint => 1,
                InductionTransport3::DirectionalUpwind => 2,
            });
            match self.methods.correction {
                InductionCorrection3::MeshScaledResidual => MESH_SCALED_RESIDUAL_FORMAT,
                InductionCorrection3::MeshScaledResidualLattice => MESH_SCALED_LATTICE_FORMAT,
                InductionCorrection3::MeshScaledResidualOnePass => MESH_SCALED_ONE_PASS_FORMAT,
                InductionCorrection3::LongestSideResidual => LONGEST_SIDE_RESIDUAL_FORMAT,
                InductionCorrection3::RectangularResidual => RECTANGULAR_RESIDUAL_FORMAT,
                _ => return Err("unregistered mesh-scaled checkpoint method".into()),
            }
        } else if self.methods.induction == InductionTransport3::DirectionalUpwind {
            w.u64(face_format.unwrap_or(FORMAT));
            w.u64(magnetic_format(self.methods.magnetic));
            w.u64(u64::from(refine));
            DIRECTIONAL_UPWIND_FORMAT
        } else if matches!(
            self.methods.magnetic,
            MagneticReconstruction3::PeriodicMetricCompact
                | MagneticReconstruction3::PeriodicMetricCubic
                | MagneticReconstruction3::PeriodicMetricCubicWide
        ) {
            w.u64(face_format.unwrap_or(FORMAT));
            w.u64(u64::from(low_dissipation));
            w.u64(u64::from(refine));
            magnetic_format(self.methods.magnetic)
        } else if refine {
            w.u64(face_format.unwrap_or(FORMAT));
            w.u64(u64::from(metric));
            w.u64(u64::from(low_dissipation));
            REFINED_CORRECTION_FORMAT
        } else if let Some(format) = face_format {
            w.u64(u64::from(metric));
            w.u64(u64::from(low_dissipation));
            format
        } else if metric {
            w.u64(u64::from(low_dissipation));
            PERIODIC_METRIC_FORMAT
        } else if low_dissipation {
            LOW_DISSIPATION_POINT_FORMAT
        } else {
            FORMAT
        };
        w.bytes(&Simulation::restart_fingerprint());
        w.bytes(&executable_fingerprint()?);
        let prefix = w.finish();
        let mut w = Encoder::new();
        let domain = self.geometry().domain();
        w.floats(&domain.anchor);
        w.floats(&domain.width);
        w.float(self.model.eos.gamma());
        w.floats(&self.model.mean_field);
        w.floats(&self.model.reference_velocity);
        w.float(self.model.field_scale);
        w.float(self.time);
        w.floats(&self.origin.position);
        put_image(&mut w, self.origin.winding);
        w.floats(&self.gauge_offset);
        w.floats(&self.initial_totals);
        w.usize(self.geometry().cells().len());
        Ok(ParentHeader {
            format,
            prefix,
            globals: w.finish(),
            witness,
        })
    }

    /// Emit the ordinary native format for a sorted subset of the global
    /// catalogue. The caller supplies exactly the rows stored on this rank.
    pub(super) fn parent_records(
        &self,
        ids: impl ExactSizeIterator<Item = usize>,
    ) -> Result<Vec<u8>> {
        if ids.len() != self.state.len() {
            return Err("wrong native record cut".into());
        }
        let mut w = Encoder::new();
        let mut last = None;
        for (i, state) in ids.zip(&self.state) {
            if last.is_some_and(|j| i <= j) {
                return Err("unordered native record cut".into());
            }
            last = Some(i);
            let g = self
                .geometry()
                .cells()
                .get(i)
                .ok_or("unknown native record ordinal")?
                .generator;
            w.u64(g.id.entity().namespace());
            w.u64(g.id.entity().counter());
            w.floats(&g.position);
            put_image(&mut w, g.winding);
            w.floats(&self.velocity[&g.id]);
            w.floats(&state.conserved);
            w.floats(&state.potential);
            w.float(state.phi);
        }
        let records = w.finish();
        if records.len() != self.state.len() * RECORD_BYTES {
            return Err("invalid moving checkpoint record count".into());
        }
        Ok(records)
    }

    /// Rebuild from a checkpoint generated by this executable, including the
    /// prescribed trajectory, auxiliary origin and original conservation scales.
    pub fn from_checkpoint(bytes: &[u8]) -> Result<(Self, Vec<u8>)> {
        let Ok(payload) = mhd_io::unseal(bytes, EARLIER_PROJECTIONS_FORMAT) else {
            return Self::from_local_parent_checkpoint(bytes, None);
        };
        let mut r = Decoder::new(payload);
        let (mut state, metadata) = Self::from_local_parent_checkpoint(r.bytes()?, None)?;
        let earlier = Self::get_earlier(&mut r, state.state.len())?;
        r.finish()?;
        state.reuse_projections()?;
        state.earlier = Some(earlier);
        Ok((state, metadata))
    }

    /// Rebuild a state written by any build, for measurement only. The stored
    /// digest of the derived cells, field and rates must match every bit of
    /// the state this build derives. Use [Self::from_checkpoint] to continue.
    pub fn inspect_checkpoint(bytes: &[u8]) -> Result<StoredState3> {
        // Measurements need no earlier projections.
        let payload = mhd_io::unseal(bytes, EARLIER_PROJECTIONS_FORMAT);
        let image = payload.map_or(Ok(bytes), |payload| Decoder::new(payload).bytes())?;
        let parent = Self::decode_any_parent(image, 0.)?;
        let writer = parent.writer;
        let (state, metadata) = Self::rebuild_parent(parent, None)?;
        Ok(StoredState3 {
            state,
            writer,
            metadata,
        })
    }

    pub(super) fn from_local_parent_checkpoint(
        bytes: &[u8],
        dual: Option<DualState3>,
    ) -> Result<(Self, Vec<u8>)> {
        let parent = Self::decode_parent(bytes, dual.as_ref().map_or(0., |d| d.injected))?;
        Self::rebuild_parent(parent, dual)
    }

    fn rebuild_parent(parent: DecodedParent, dual: Option<DualState3>) -> Result<(Self, Vec<u8>)> {
        let DecodedParent {
            domain,
            sites,
            velocity,
            translation,
            model,
            methods,
            saved,
            states,
            metadata,
            expected,
            writer: _,
        } = parent;
        let mut restored = Self::assemble_integrals(
            domain,
            &sites,
            (velocity, translation),
            model,
            methods,
            Some(saved),
            |geometry, owner| Ok(states[&geometry.cell(owner)?.generator.id]),
        )?;
        if restored.derived_witness() != expected {
            return Err("3D restart derived-state mismatch".into());
        }
        if let Some(dual) = dual {
            restored.install_dual_energy(dual)?;
        }
        Ok((restored, metadata))
    }

    /// Every restart decodes here, so it accepts only this executable's files.
    fn decode_parent(bytes: &[u8], injected_energy: f64) -> Result<DecodedParent> {
        let parent = Self::decode_any_parent(bytes, injected_energy)?;
        if parent.writer != [Simulation::restart_fingerprint(), executable_fingerprint()?] {
            return Err("3D restart source or executable fingerprint mismatch".into());
        }
        Ok(parent)
    }

    fn decode_any_parent(bytes: &[u8], injected_energy: f64) -> Result<DecodedParent> {
        let cell_average = CELL_AVERAGE_FORMATS.into_iter().find_map(|(format, face)| {
            mhd_io::unseal(bytes, format)
                .ok()
                .map(|payload| (payload, face))
        });
        let mut translation = None;
        let translated = mhd_io::unseal(bytes, SPLIT_TRANSLATED_METRIC_FORMAT)
            .map(|payload| (payload, SPLIT_TRANSLATED_METRIC))
            .or_else(|_| {
                mhd_io::unseal(bytes, SPLIT_RESOLVED_FACES_METRIC_FORMAT)
                    .map(|payload| (payload, SPLIT_RESOLVED_FACES_METRIC))
            })
            .or_else(|_| {
                mhd_io::unseal(bytes, SPLIT_RESOLVED_LIMITERS_METRIC_FORMAT)
                    .map(|payload| (payload, SPLIT_RESOLVED_LIMITERS_METRIC))
            })
            .or_else(|_| {
                mhd_io::unseal(bytes, SPLIT_COMPACT_METRIC_FORMAT)
                    .map(|payload| (payload, SPLIT_COMPACT_METRIC))
            });
        let (mut r, methods) = if let Ok((payload, methods)) = translated {
            let mut reader = Decoder::new(payload);
            translation = Some(reader.floats()?);
            (reader, methods)
        } else if let Some((payload, correction)) = [
            (
                MESH_SCALED_RESIDUAL_FORMAT,
                InductionCorrection3::MeshScaledResidual,
            ),
            (
                RECTANGULAR_RESIDUAL_FORMAT,
                InductionCorrection3::RectangularResidual,
            ),
            (
                LONGEST_SIDE_RESIDUAL_FORMAT,
                InductionCorrection3::LongestSideResidual,
            ),
            (
                MESH_SCALED_ONE_PASS_FORMAT,
                InductionCorrection3::MeshScaledResidualOnePass,
            ),
            (
                MESH_SCALED_LATTICE_FORMAT,
                InductionCorrection3::MeshScaledResidualLattice,
            ),
        ]
        .into_iter()
        .find_map(|(format, method)| Some((mhd_io::unseal(bytes, format).ok()?, method)))
        {
            let mut reader = Decoder::new(payload);
            let face = get_face(&mut reader)?;
            let magnetic = get_full_magnetic(&mut reader)?;
            let induction = match reader.u64()? {
                0 => InductionTransport3::LinearUpwind,
                1 => InductionTransport3::LowDissipationPoint,
                2 => InductionTransport3::DirectionalUpwind,
                _ => return Err("invalid checkpoint induction transport".into()),
            };
            (
                reader,
                CoupledMethods3 {
                    induction,
                    magnetic,
                    face,
                    correction,
                },
            )
        } else if let Ok(payload) = mhd_io::unseal(bytes, DIRECTIONAL_UPWIND_FORMAT) {
            let mut reader = Decoder::new(payload);
            let face = get_face(&mut reader)?;
            let magnetic = get_full_magnetic(&mut reader)?;
            let correction = Self::get_correction(&mut reader)?;
            (
                reader,
                CoupledMethods3 {
                    induction: InductionTransport3::DirectionalUpwind,
                    magnetic,
                    face,
                    correction,
                },
            )
        } else if let Some((payload, magnetic)) = [
            MagneticReconstruction3::PeriodicMetricCompact,
            MagneticReconstruction3::PeriodicMetricCubic,
            MagneticReconstruction3::PeriodicMetricCubicWide,
        ]
        .into_iter()
        .find_map(|method| {
            mhd_io::unseal(bytes, magnetic_format(method))
                .ok()
                .map(|payload| (payload, method))
        }) {
            let mut reader = Decoder::new(payload);
            let face = get_face(&mut reader)?;
            let induction = get_induction(&mut reader)?;
            let correction = Self::get_correction(&mut reader)?;
            (
                reader,
                CoupledMethods3 {
                    induction,
                    magnetic,
                    face,
                    correction,
                },
            )
        } else if let Ok(payload) = mhd_io::unseal(bytes, REFINED_CORRECTION_FORMAT) {
            let mut reader = Decoder::new(payload);
            let face = get_face(&mut reader)?;
            let methods =
                get_face_methods(&mut reader, face, InductionCorrection3::RefineResidual)?;
            (reader, methods)
        } else if let Some((payload, face)) = cell_average {
            let mut reader = Decoder::new(payload);
            let methods = get_face_methods(&mut reader, face, InductionCorrection3::Screened)?;
            (reader, methods)
        } else if let Ok(payload) = mhd_io::unseal(bytes, PERIODIC_METRIC_FORMAT) {
            let mut reader = Decoder::new(payload);
            let induction = get_induction(&mut reader)?;
            (
                reader,
                CoupledMethods3 {
                    induction,
                    magnetic: MagneticReconstruction3::PeriodicMetric,
                    ..CoupledMethods3::default()
                },
            )
        } else {
            let (payload, induction) = match mhd_io::unseal(bytes, FORMAT) {
                Ok(payload) => (payload, InductionTransport3::LinearUpwind),
                Err(error) => (
                    mhd_io::unseal(bytes, LOW_DISSIPATION_POINT_FORMAT).map_err(|_| error)?,
                    InductionTransport3::LowDissipationPoint,
                ),
            };
            (
                Decoder::new(payload),
                CoupledMethods3 {
                    induction,
                    ..CoupledMethods3::default()
                },
            )
        };
        let mut digest = || -> Result<[u8; 32]> {
            let bytes = r.bytes()?.try_into();
            bytes.map_err(|_| "invalid 3D restart fingerprint length".into())
        };
        let writer = [digest()?, digest()?];
        let metadata = r.bytes()?.to_vec();
        let domain = Domain3 {
            anchor: r.floats()?,
            width: r.floats()?,
            boundary: Boundary3::Periodic,
        };
        let model = Model3 {
            eos: mhd_core::IdealGas::new(r.float()?)?,
            mean_field: r.floats()?,
            reference_velocity: r.floats()?,
            field_scale: r.float()?,
        };
        let saved = Continuation {
            time: r.float()?,
            origin: AuxiliaryOrigin3 {
                position: r.floats()?,
                winding: get_image(&mut r)?,
            },
            gauge_offset: r.floats()?,
            initial_totals: r.floats()?,
            injected_energy,
        };
        let count = r.count(RECORD_BYTES)?;
        if count == 0 || count > HalfSpaceOracle3::MAX_PRODUCT_GENERATORS {
            return Err("unsupported 3D restart cell count".into());
        }
        let mut sites = Vec::<Generator3>::with_capacity(count);
        let mut velocity = BTreeMap::new();
        let mut states = BTreeMap::new();
        for _ in 0..count {
            let id = CellId::new(EntityId::new(r.u64()?, r.u64()?));
            if sites.last().is_some_and(|g| g.id >= id) {
                return Err("3D restart IDs must increase".into());
            }
            sites.push(Generator3 {
                id,
                position: r.floats()?,
                winding: get_image(&mut r)?,
            });
            velocity.insert(id, r.floats()?);
            let cell = CellState3 {
                conserved: r.floats()?,
                potential: r.floats()?,
                phi: r.float()?,
            };
            if !cell
                .conserved
                .iter()
                .chain(&cell.potential)
                .chain([&cell.phi])
                .all(|v| v.is_finite())
            {
                return Err("nonfinite 3D restart state".into());
            }
            states.insert(id, cell);
        }
        let expected: [u8; 32] = r
            .bytes()?
            .try_into()
            .map_err(|_| "invalid 3D restart witness length")?;
        r.finish()?;
        Ok(DecodedParent {
            domain,
            sites,
            velocity,
            translation,
            model,
            methods,
            saved,
            states,
            metadata,
            expected,
            writer,
        })
    }

    /// Rebind one reviewed resolved-limiter checkpoint to the opt-in unit
    /// chart build. The rebuild verifies the stored derived-state witness and
    /// must reproduce every byte of the rebound file on serialization.
    #[cfg(feature = "rounded-unit-periodic-chart")]
    pub fn migrate_rounded_unit_checkpoint(
        bytes: &[u8],
        expected_checkpoint: [u8; 32],
        previous_source: [u8; 32],
        previous_executable: [u8; 32],
    ) -> Result<Vec<u8>> {
        if mhd_io::digest(&[bytes]) != expected_checkpoint {
            return Err("rounded-chart migration input digest differs".into());
        }
        let payload = mhd_io::unseal(bytes, SPLIT_RESOLVED_LIMITERS_METRIC_FORMAT)?;
        let translation: [f64; 3] = Decoder::new(payload).floats()?;
        let mut old = Encoder::new();
        old.floats(&translation);
        old.bytes(&previous_source);
        old.bytes(&previous_executable);
        let old = old.finish();
        let data = payload
            .strip_prefix(old.as_slice())
            .ok_or("rounded-chart migration source or executable fingerprint differs")?;

        let mut current = Encoder::new();
        current.floats(&translation);
        current.bytes(&Simulation::restart_fingerprint());
        current.bytes(&executable_fingerprint()?);
        let mut rebound = current.finish();
        rebound.extend_from_slice(data);
        let candidate = mhd_io::seal(SPLIT_RESOLVED_LIMITERS_METRIC_FORMAT, &rebound);
        let (restored, metadata) = Self::from_checkpoint(&candidate)?;
        let domain = restored.geometry().domain();
        if domain.anchor != [0.; 3] || domain.width != [1.; 3] {
            return Err("rounded-chart migration requires a periodic unit cube".into());
        }
        if restored.checkpoint_bytes(&metadata)? != candidate {
            return Err("rounded-chart migration changed restored checkpoint data".into());
        }
        Ok(candidate)
    }

    fn get_correction(reader: &mut Decoder<'_>) -> Result<InductionCorrection3> {
        match reader.u64()? {
            0 => Ok(InductionCorrection3::Screened),
            1 => Ok(InductionCorrection3::RefineResidual),
            _ => Err("invalid checkpoint induction correction".into()),
        }
    }

    pub fn write_checkpoint(&self, path: &Path, metadata: &[u8]) -> Result<()> {
        Ok(mhd_io::write_atomic(
            path,
            &self.checkpoint_bytes(metadata)?,
        )?)
    }

    pub fn read_checkpoint(path: &Path) -> Result<(Self, Vec<u8>)> {
        Self::from_checkpoint(&std::fs::read(path)?)
    }
}
