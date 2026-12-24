//! Three-dimensional galaxies with gas on a moving mesh, dark matter and stars.
//!
//! The gas solver follows the published moving-mesh method (Springel 2010,
//! MNRAS 401, 791, with the time integration of Pakmor et al. 2016, MNRAS 455,
//! 1134). It has no magnetic field. Gravity uses the isolated tree of the
//! `cosmology` crate and star formation the `galaxy-ism` crate.

pub mod cosmic;
pub mod gas;
pub mod models;
pub mod restart;
pub mod search;
pub mod system;
pub mod vector;
pub mod voronoi;
