//! Optional on-rank CPU work and per-tick timings. No MPI object
//! crosses a team boundary. These fields are never checkpointed.
use super::*;

#[derive(Clone, Copy, Debug, Default)]
pub struct MovingProfile3 {
    /// From the start of an advance to the first mixed tick, including
    /// mesh velocity selection, first slopes and ownership setup.
    pub opening: Duration,
    /// Global and resident face cursors on the mixed tick before any
    /// synchronized retirement. Each of the two posting passes uses the latter.
    pub face_clocks: Option<[usize; 2]>,
    /// Global faces, additional pairs retained by the schedule, and
    /// their allocated payload bytes. Excludes the shared stencil keys.
    pub clock_pairs: Option<[usize; 3]>,
    /// Owned cells, gas and trace rows, then heap bytes for the ledger,
    /// incident faces, gas and trace inverse lookups before posting.
    pub inverse_indices: Option<[usize; 7]>,
    /// Previous and next incident face counts, migrated cell count and global
    /// face count when opening directly from a distributed Lloyd endpoint.
    pub reopened_faces: Option<[usize; 4]>,
    /// Global cells, local cells and remote payload bytes (including headers)
    /// on the one transient state exchange at a distributed reopening.
    pub parent_exchange: Option<[usize; 3]>,
    /// Global, owned, gas (with ghosts), potential (with ghosts) and
    /// received clock bytes at the last distributed opening attempt.
    pub opening_rows: Option<[usize; 5]>,
    /// On a voting reopening, true if all owners certified the caps.
    /// Clock packet bytes above exclude the fixed-size reduction and agreement.
    pub clock_caps_certified: Option<bool>,
    /// Flux producers used directly from this drift's checked tensor cut.
    pub reused_flux_jobs: Option<usize>,
    /// Global faces, local flux jobs and bytes of saved peer indices
    /// reused at the last accepted Lloyd reopening before any new drift.
    pub reopened_routes: Option<[usize; 3]>,
    /// Reused operator flag, row and transpose entries, remote entries,
    /// remote sources, sent and received coefficients and received bytes.
    /// The subsequent drift has a separate column_exchange counter.
    pub opening_matrix: Option<[usize; 8]>,
    /// Canonical fluxes contributed, received from other ranks, global
    /// face count, and incoming sealed block bytes at a Lloyd close.
    pub close_fluxes: Option<[usize; 4]>,
    /// Lloyd witness rounds, largest number of flux rows and peak sealed
    /// packet bytes in one round. The writer includes its own local packet.
    pub close_flux_blocks: Option<[usize; 3]>,
    /// Ordered cell witness intervals, peak packed rows, peak sealed
    /// packet bytes including the local block and remote bytes received.
    pub close_cell_blocks: Option<[usize; 4]>,
    /// Primary face catalogue on this rank at acceptance, as reported by
    /// ValidatedGeometry3::surface_storage. Only sampled on profiled runs.
    pub accepted_surfaces: Option<[usize; 9]>,
    /// Full records, metric rows and export cache at acceptance and after
    /// the next mixed opening. See ValidatedGeometry3::surface_routing.
    pub accepted_routing: Option<[usize; 9]>,
    pub reopened_routing: Option<[usize; 9]>,
    /// Owned rate rows, rows assembled here, global cells, incoming sealed
    /// rate bytes and incoming summary bytes, excluding transport framing.
    pub close_rates: Option<[usize; 5]>,
    /// Global, owned, gas stencil, ordered review, union and native rows
    /// serialized here at a synchronized owner-gas close.
    pub close_gas: Option<[usize; 6]>,
    /// Fingerprint of the actual ordered coefficients saved for this
    /// rank's next opening, including exact zeros and the preconditioner.
    pub close_matrix_key: Option<[u8; 32]>,
    /// Global cells, curl rows evaluated, temporary field rows, witness
    /// storage before release and accepted rows retained at this rank.
    pub close_field: Option<[usize; 5]>,
    /// Global, owner, gas, A, phi, A slope and limited donor row counts.
    /// Recorded both at a mixed close and on the next compact reopening.
    pub magnetic_inputs: Option<[usize; 7]>,
    /// Global and stored quadratic sample counts, followed by outgoing
    /// and incoming peer checks for the synchronized curl operator.
    pub close_curl: Option<[usize; 4]>,
    /// Velocity selection, including Lloyd tessellations, excluding restaging.
    pub motion: Duration,
    /// Velocity-dependent operators and fluid rates at the unchanged sites.
    pub restaging: Duration,
    /// Time proving fixed incidence over the entire interval.
    pub path_proof: Duration,
    /// This rank's delegated Lloyd clips and continuous path checks.
    pub local_predictions: usize,
    pub local_proofs: usize,
    /// Global counts for distributed opening only. Byte counts exclude
    /// the delivery framing and count each body once.
    pub prediction_clips: usize,
    pub prediction_bytes: usize,
    /// Sum over irregular Lloyd builds. Counts describe the finished
    /// temporary catalogues before disposal, excluding the parent.
    pub lloyd_cells: usize,
    pub lloyd_faces: usize,
    pub lloyd_global_faces: usize,
    pub lloyd_imports: usize,
    pub lloyd_received: usize,
    /// Restricted-coordinate Lloyd iterations only. Includes the initial rebuild.
    pub owner_rebuilds: usize,
    pub peak_prediction_sites: usize,
    pub prediction_retries: usize,
    pub path_checks: usize,
    pub path_bytes: usize,
    /// Real sites in the broad and exact covers, summed over local owner proofs.
    pub path_sites: [usize; 2],
    /// Sum over search openings of full and locally retained trajectories.
    pub path_index: [usize; 2],
    /// Rebuild the moving geometry, operators and swept measures.
    pub geometry: Duration,
    /// Portion of geometry spent materializing sites and constructing
    /// validated geometry and vertex supports, including packet traffic.
    pub tessellation: Duration,
    /// Global counts for an owner-clipped drift. Zero on other paths.
    pub clipping: ClipCensus3,
    /// Number of exact clipping tasks assigned to this rank.
    pub local_clips: usize,
    /// Sites in this rank's clipping index for a distributed irregular drift.
    pub drift_sites: Option<usize>,
    /// Exact geometry paired by incident ranks on an irregular mixed tick.
    pub drift_assembly: Option<moving_mesh::three_d::DriftAssembly3>,
    /// Mixed tick cell rates integrated here, sent and imported, then
    /// the number of scalar face rates computed for incidences or fluxes.
    pub motion_rows: Option<[usize; 4]>,
    /// Cell and face ordinal index payload bytes for the mixed drift.
    pub motion_index_bytes: Option<[usize; 2]>,
    /// Predictor, exchange, magnetic field and gas closure.
    pub prediction: Duration,
    /// Portion of prediction building potential and cleaning subscriptions.
    pub potential_plan: Duration,
    /// Rows checked for the mean and additional rows beyond the local gas stencil.
    pub mean_rows: [usize; 2],
    /// Portion of rates spent constructing the partitioned correction,
    /// including scale checks and all repeated exchange plans.
    pub projection_setup: Duration,
    /// Projection setup and rate evaluation including face exchanges.
    pub rates: Duration,
    /// Within rates, reconstruction through flux scatter, including face exchange.
    pub flux: Duration,
    /// Within rates, cell potential, gauge and defect evaluation after scatter,
    /// including the timestep bound and completion of the keyed maps.
    pub induction: Duration,
    /// Intermediate correction including sparse actions and reductions.
    pub correction: Duration,
    /// Number of cells in this metric, zero on a common Heun step.
    pub cells: usize,
    /// Geometric derivative rows on this rank for the future side.
    pub derivative_rows: usize,
    /// The cell owner applied the derivative before publishing the synchronized rate.
    pub synchronized_rows: bool,
    /// Physical field rows computed here, before any delivery.
    pub field_rows: usize,
    /// True if the quadratic correction matrix has owner-only entries.
    pub local_matrix: bool,
    /// Stored nonzero-pattern entries, including exact cancellations.
    pub matrix_rows: usize,
    /// Entries held for the transpose action.
    pub matrix_columns: usize,
    /// Number of quadratic field fits actually built for the future side.
    pub quadratic_fits: usize,
    /// True for a rank-local fit map, including a cut covering every site.
    pub local_fits: bool,
    /// Cell/face linear fit pairs built for this drift on the rank.
    pub linear_fits: usize,
    /// True for the union of owned cells and locally solved face endpoints.
    pub local_linear: bool,
    /// Number of cell-average gas polynomials fitted on this rank.
    pub gas_fits: usize,
    /// Incident swept volumes, left producers and global face count for this
    /// tick. Zero on common Heun steps and on the shared sweep path.
    pub sweep_faces: usize,
    pub sweep_producers: usize,
    pub sweep_global: usize,
    /// Elapsed time in the distributed sweep including the rank agreement.
    pub sweep_time: Duration,
    /// True only when this endpoint stores incident vertex supports.
    pub incident_supports: bool,
    /// Exact support and derivative inventory at this endpoint.
    pub support_faces: usize,
    /// Surface covariance tensors copied into the quadratic curl operator.
    /// Includes off-rank faces needed only for transpose columns.
    pub moment_faces: usize,
    /// Operator adjacency at the end of the prediction. Rows, sides,
    /// allocated slots, bytes per slot and dense recovery flag.
    pub operator_incidences: Option<[usize; 5]>,
    /// Global faces, additional metric slots, slot width, shared flag and
    /// distinct metric reads after validation on the drift and reopening.
    pub operator_faces: Option<[usize; 5]>,
    /// Global cells, extra projected slots, slot width and shared flag.
    pub operator_cells: Option<[usize; 4]>,
    /// Owned limiters, distinct local donors, sent rows and remote rows.
    pub limited_slopes: Option<[usize; 4]>,
    pub reopening_slopes: Option<[usize; 4]>,
    /// Static fits carried over from the same synchronized cut, before repartition.
    pub reused_fits: Option<usize>,
    /// Faces visited, endpoint uses, prepared fits, sample uses, prepared
    /// samples and peak live samples, separately on drifts and reopenings.
    pub sample_work: Option<[usize; 6]>,
    pub reopening_sample_work: Option<[usize; 6]>,
    pub reopened_operator_faces: Option<[usize; 5]>,
    pub reopened_operator_cells: Option<[usize; 4]>,
    /// Operator storage before transport trimming. Same five columns as
    /// operator_incidences followed by degree bytes, window samples, image
    /// bytes and direct slots. A sparse reopening uses the previous owners.
    pub fit_setup: Option<[usize; 9]>,
    pub reopen_setup: Option<[usize; 9]>,
    /// Same measurement after reevaluating rates on the old Lloyd cut.
    pub reopened_incidences: Option<[usize; 5]>,
    /// Off-rank projection entries sent and received, then received packet bytes.
    pub column_exchange: [usize; 3],
    pub support_vertices: usize,
    pub support_planes: usize,
    pub polygon_rates: usize,
    /// Actual team size observed inside drift.
    pub workers: usize,
}

/// Magnetic inputs at the synchronized end of an irregular Lloyd window.
#[derive(Clone, Copy, Default, PartialEq, Eq)]
pub(super) enum ClosingSamples {
    #[default]
    Gathered,
    Split,
    LocalCurl,
    LocalTensors,
    RankMetrics,
    OwnerIncidences,
    TransportAdjacency,
    SparseSetup,
    FirstRingKeys,
    SharedFaces,
    AuditFaces,
    OwnerSlopes,
}

impl ClosingSamples {
    pub fn face_view(self) -> Option<bool> {
        match self {
            Self::SharedFaces | Self::OwnerSlopes => Some(false),
            Self::AuditFaces => Some(true),
            _ => None,
        }
    }

    pub fn first_ring(self) -> bool {
        self == Self::FirstRingKeys || self.face_view().is_some()
    }

    pub fn sparse(self) -> bool {
        self == Self::SparseSetup || self.first_ring()
    }

    pub fn local_curl(self) -> bool {
        self == Self::LocalCurl || self.local_tensors()
    }

    pub fn owner_incidences(self) -> bool {
        matches!(self, Self::OwnerIncidences | Self::TransportAdjacency) || self.sparse()
    }

    pub fn local_tensors(self) -> bool {
        matches!(self, Self::LocalTensors | Self::RankMetrics) || self.owner_incidences()
    }
}

#[derive(Default)]
pub(super) struct Work<'a> {
    pub sweeps: Option<&'a dyn metric::SweepTransport>,
    pub owner_lloyd: bool,
    pub partitioned_mean: bool,
    pub partitioned_gas: bool,
    pub lloyd_close: bool,
    pub incident_close: bool,
    pub replay_planes: bool,
    pub owner_parent: bool,
    pub stencil_open: bool,
    pub compact_columns: bool,
    pub writer_rates: bool,
    pub owner_gas_close: bool,
    pub owner_close_matrix: bool,
    pub owner_close_field: bool,
    pub closing_samples: ClosingSamples,
    pub tight_path: bool,
    pub path_halo: bool,
    pub cap_clock: bool,
    /// Ordered digest of all producer blocks for on-demand field collection.
    pub field_key: Option<[u8; 32]>,
    /// Expected digest of this rank's subscriptions at the next opening.
    pub gas_halo: Option<[u8; 32]>,
    pub closing_routes: Option<Box<stage::stencil::ReopenRoutes>>,
    pub owner_columns: bool,
    pub incident_supports: bool,
    pub team: Option<&'a parallel::RankTeam>,
    pub profile: Option<MovingProfile3>,
}

impl Work<'_> {
    pub fn start(&self) -> Option<Instant> {
        self.profile.as_ref().map(|_| Instant::now())
    }

    pub fn finish(
        &mut self,
        start: Option<Instant>,
        record: impl FnOnce(&mut MovingProfile3, Duration),
    ) {
        if let (Some(t), Some(p)) = (start, self.profile.as_mut()) {
            record(p, t.elapsed());
        }
    }

    pub fn compute<T: Send>(&self, f: impl FnOnce() -> T + Send) -> T {
        on_team(self.team, f)
    }
}

pub(super) fn on_team<T: Send>(
    team: Option<&parallel::RankTeam>,
    f: impl FnOnce() -> T + Send,
) -> T {
    match team {
        Some(pool) => pool.install(f),
        None => f(),
    }
}
