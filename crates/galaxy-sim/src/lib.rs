//! Three-dimensional galaxies with gas on a moving mesh, dark matter and stars.
//!
//! The gas solver follows the published moving-mesh method (Springel 2010,
//! MNRAS 401, 791, with the time integration of Pakmor et al. 2016, MNRAS 455,
//! 1134). It has no magnetic field. Gravity uses the isolated tree of the
//! `cosmology` crate and star formation the `galaxy-ism` crate. Black holes
//! swallow gas and heat it.

pub mod cosmic;
pub mod disc;
pub mod dust;
pub mod gas;
pub mod holes;
pub mod layer;
pub mod magnetic;
pub mod models;
pub mod restart;
pub mod search;
pub mod system;
pub mod vector;
pub mod voronoi;
