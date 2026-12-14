//! Optional on-rank CPU work and per-tick timings. No MPI object
//! crosses a team boundary. These fields are never checkpointed.
use super::*;

#[derive(Clone, Copy, Debug, Default)]
pub struct MovingProfile3 {
    /// From the start of an advance to the first mixed tick, including
    /// mesh velocity selection, first slopes and ownership setup.
    pub opening: Duration,
    /// Rebuild the moving geometry, operators and swept measures.
    pub geometry: Duration,
    /// Portion of geometry spent materializing sites and constructing
    /// validated geometry and vertex supports, including packet traffic.
    pub tessellation: Duration,
    /// Global counts for an owner-clipped drift. Zero on other paths.
    pub clipping: ClipCensus3,
    /// Number of exact clipping tasks assigned to this rank.
    pub local_clips: usize,
    /// Predictor, exchange, magnetic field and gas closure.
    pub prediction: Duration,
    /// Projection setup and rate evaluation including face exchanges.
    pub rates: Duration,
    /// Intermediate correction including sparse actions and reductions.
    pub correction: Duration,
    /// Number of cells in this metric, zero on a common Heun step.
    pub cells: usize,
    /// Geometric derivative rows on this rank for the future side.
    pub derivative_rows: usize,
    /// Physical field rows computed here, before any delivery.
    pub field_rows: usize,
    /// True if the quadratic correction matrix has owner-only entries.
    pub local_matrix: bool,
    /// Stored nonzero-pattern entries, including exact cancellations.
    pub matrix_rows: usize,
    /// Entries held for the transpose action.
    pub matrix_columns: usize,
    /// Number of cell-average gas polynomials fitted on this rank.
    pub gas_fits: usize,
    /// Actual team size observed inside drift.
    pub workers: usize,
}

#[derive(Default)]
pub(super) struct Work<'a> {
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
