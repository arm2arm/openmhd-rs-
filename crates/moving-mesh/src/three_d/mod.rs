//! Serial 3D half-space geometry, prescribed motion rates and predictive Lloyd motion.
//!
//! Topological predicates operate on exact dyadic input coordinates. Scientific
//! integrals are compensated binary64 estimates, validated separately. This is
//! not an arbitrary-degeneracy robustness or geometry-acceptance claim.

mod advance;
pub mod bounded;
mod clip;
mod cubic_moments;
mod exact;
pub mod fit;
pub mod kinetic;
mod lloyd;
mod moments;
mod motion;
pub mod motion_io;
pub mod operator_mesh;
mod oracle;
mod oriented;
pub mod owned_fixture;
mod persistent_vertex;
mod polygon_motion;
mod remap;
mod routed_faces;
pub mod sweeps;
#[cfg(test)]
mod test_ranks;
mod types;

pub use advance::{
    FaceChange3, GeneratorPath3, MeshStep3, MeshStepError3, advance_generators3,
    generator_endpoints3,
};
pub use lloyd::{
    GasMotion3, LloydCentroids3, LloydConfig3, LloydError3, LloydStep3, OwnerLloyd3,
    predict_lloyd_step3, predict_lloyd_velocities3, predict_lloyd_with,
    predict_local_flow_lloyd_velocities3, predict_owner_lloyd_velocities3,
};
pub use motion::{
    CellMotionRate3, FaceMotionRate3, LocalMotionPlan3, LocalMotionRates3, MotionRateError3,
    MotionRates3, prescribed_motion_rates3,
};
pub use oracle::{
    CartesianDeparture3, ClipCensus3, CubicCartesianDeparture3, DepartureSide3, HalfSpaceOracle3,
    IndexedPeriodicFaces3, LeftOwner3, LloydCensus3, LloydSchedule3, LocalSupportedGeometry3,
    OrientedFaceMomentRate3, PeriodicSitePatch3,
};
pub use oriented::OrientedFace3;
pub use polygon_motion::{
    CubicPolygonMotion3, PolygonMotion3, PrescribedCubicPolygonRates3, PrescribedPolygonRates3,
};
pub use remap::{SiteOverlap3, SiteOverlaps3};
pub use types::*;
