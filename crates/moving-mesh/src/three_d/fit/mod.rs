//! Three-dimensional point fits and reconstructions from region averages.
mod average;
mod bounds;
mod cubic;
mod qr;
mod rate;
mod vector;
pub use rate::QuadraticSampleRates3;

pub use cubic::{CUBIC_TERMS, cubic_basis, cubic_weights};

use super::{Image3, Tensor3, Vec3};
pub use average::{CellAverageFit3, CellAveragePolynomial3};
use bounds::Bound as B;
use galaxy_types::CellId;
use mhd_parallel::peers::Words;
use qr::{Qr, length};
use std::collections::BTreeMap;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FitOrder3 {
    Linear,
    Quadratic,
    Cubic,
}
impl FitOrder3 {
    pub fn columns(self) -> usize {
        match self {
            Self::Linear => 4,
            Self::Quadratic => 10,
            Self::Cubic => 20,
        }
    }
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FitError3 {
    InvalidVolume,
    InvalidSample,
    DuplicateSample,
    InsufficientSamples,
    RankDeficient,
    IllConditioned,
    PeriodicFitDecisionUnresolved,
    NonFinite,
    ImageOverflow,
    MissingNeighbour,
    UnsupportedBoundary,
    MotionMismatch,
    SampleLimit,
}
impl std::fmt::Display for FitError3 {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{self:?}")
    }
}
impl std::error::Error for FitError3 {}

impl FitError3 {
    const ALL: [Self; 13] = [
        Self::InvalidVolume,
        Self::InvalidSample,
        Self::DuplicateSample,
        Self::InsufficientSamples,
        Self::RankDeficient,
        Self::IllConditioned,
        Self::PeriodicFitDecisionUnresolved,
        Self::NonFinite,
        Self::ImageOverflow,
        Self::MissingNeighbour,
        Self::UnsupportedBoundary,
        Self::MotionMismatch,
        Self::SampleLimit,
    ];
    pub(super) fn code(self) -> u8 {
        self as u8
    }
    pub(super) fn from_code(code: u8) -> Option<Self> {
        Self::ALL.get(usize::from(code)).copied()
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct SampleKey3 {
    pub owner: CellId,
    pub image: Image3,
}
#[derive(Clone, Copy, Debug)]
pub struct StencilSample3 {
    pub key: SampleKey3,
    pub displacement: Vec3,
    /// Required for the one-ring linear fit. Higher-degree ring fits use 1/r.
    pub face_area: Option<f64>,
}
#[derive(Clone, Debug)]
pub struct FitQuality3 {
    pub samples: usize,
    pub rank: usize,
    pub h: f64,
    pub scales: Vec<f64>,
    pub permutation: Vec<usize>,
    pub positive_diagonal: Vec<f64>,
    pub kappa1_r: f64,
    pub inverse_r_norm1: f64,
    pub kappa1_bounds: [f64; 2],
    pub pivot_ratio_bounds: [f64; 2],
    pub coefficient_l1: Vec<f64>,
}
#[derive(Clone, Copy, Debug)]
pub struct ScalarJet3 {
    pub value: f64,
    pub gradient: Vec3,
    pub hessian: Option<Tensor3>,
    pub weighted_rms_residual: f64,
}

#[derive(Clone, Debug)]
pub struct PointFit3 {
    pub order: FitOrder3,
    pub quality: FitQuality3,
    samples: Vec<StencilSample3>,
    weights: Vec<f64>,
    triangular: Vec<Vec<f64>>,
    map: Vec<Vec<f64>>,
    metric_radius_factor: Option<f64>,
}

/// Coordinate indices of the ten unscaled degree-three monomials appended
/// to the quadratic Taylor basis.
pub const CUBIC_TERMS3: [[usize; 3]; 10] = [
    [0, 0, 0],
    [0, 0, 1],
    [0, 0, 2],
    [0, 1, 1],
    [0, 1, 2],
    [0, 2, 2],
    [1, 1, 1],
    [1, 1, 2],
    [1, 2, 2],
    [2, 2, 2],
];

fn basis(d: Vec3) -> [f64; 10] {
    let [x, y, z] = d;
    [
        1.,
        x,
        y,
        z,
        x * x * 0.5,
        y * y * 0.5,
        z * z * 0.5,
        x * y,
        x * z,
        y * z,
    ]
}
fn basis_bounds(d: [B; 3]) -> [B; 10] {
    let [x, y, z] = d;
    let half = B::point(0.5);
    [
        B::point(1.),
        x,
        y,
        z,
        x.mul(x).mul(half),
        y.mul(y).mul(half),
        z.mul(z).mul(half),
        x.mul(y),
        x.mul(z),
        y.mul(z),
    ]
}
impl PointFit3 {
    /// Values passed to apply must follow samples() order (full owner/image keys).
    pub fn build(
        order: FitOrder3,
        volume: f64,
        samples: Vec<StencilSample3>,
    ) -> Result<Self, FitError3> {
        Self::build_on_support(order, volume, samples, None)
    }

    pub(super) fn metric_polynomial(
        order: FitOrder3,
        volume: f64,
        samples: Vec<StencilSample3>,
        gaps: &BTreeMap<SampleKey3, f64>,
        radius_factor: f64,
    ) -> Result<Self, FitError3> {
        Self::build_on_support(order, volume, samples, Some((gaps, radius_factor)))
    }

    fn build_on_support(
        order: FitOrder3,
        volume: f64,
        mut samples: Vec<StencilSample3>,
        metric: Option<(&BTreeMap<SampleKey3, f64>, f64)>,
    ) -> Result<Self, FitError3> {
        let p = order.columns();
        let n = samples.len();
        if !volume.is_normal() || volume < 0. {
            return Err(FitError3::InvalidVolume);
        }
        if n <= p {
            return Err(FitError3::InsufficientSamples);
        }
        if n > if metric.is_some() { 4096 } else { 256 } {
            return Err(FitError3::SampleLimit);
        }
        samples.sort_by_key(|s| s.key);
        if samples.windows(2).any(|w| w[0].key == w[1].key) {
            return Err(FitError3::DuplicateSample);
        }
        let h = volume.cbrt();
        let hb = B::cbrt(volume);
        let mut a = vec![Vec::with_capacity(n); p];
        let mut ab = vec![Vec::with_capacity(n); p];
        let mut weights = Vec::with_capacity(n);
        for sample in &samples {
            let d = sample.displacement;
            if d.iter().any(|a| !a.is_finite()) || (metric.is_none() && d == [0.; 3]) {
                return Err(FitError3::InvalidSample);
            }
            let db = if metric.is_some() {
                d.map(|v| {
                    if v == 0. {
                        B::point(0.)
                    } else {
                        B(bounds::next(v, false), bounds::next(v, true))
                    }
                })
            } else {
                d.map(B::point)
            };
            let (sw, sb) = if let Some((gaps, radius_factor)) = metric {
                let gap = *gaps.get(&sample.key).ok_or(FitError3::InvalidSample)?;
                let scaled_r = B::norm(&db).div(hb.mul(B::point(radius_factor)));
                let possible = B::point(1.).sub(scaled_r.mul(scaled_r));
                let nonnegative = B(possible.0.max(0.), possible.1.min(1.));
                if !(0. < gap && gap <= 1.) || nonnegative.0 > nonnegative.1 {
                    return Err(FitError3::InvalidSample);
                }
                (gap * gap, nonnegative.mul(nonnegative))
            } else {
                let (w, wb) = match order {
                    FitOrder3::Linear => {
                        let a = sample.face_area.ok_or(FitError3::InvalidSample)?;
                        (a, B::point(a))
                    }
                    FitOrder3::Quadratic | FitOrder3::Cubic => {
                        (1. / length(&d), B::point(1.).div(B::norm(&db)))
                    }
                };
                if !w.is_finite() || w <= 0. {
                    return Err(FitError3::InvalidSample);
                }
                (w.sqrt(), wb.sqrt())
            };
            if sw <= 0. || !sw.is_finite() {
                return Err(FitError3::InvalidSample);
            }
            weights.push(sw);
            let u = d.map(|v| v / h);
            let ub = db.map(|v| v.div(hb));
            let x = basis(u);
            let xb = basis_bounds(ub);
            for j in 0..p.min(10) {
                a[j].push(sw * x[j]);
                ab[j].push(sb.mul(xb[j]));
            }
            if order == FitOrder3::Cubic {
                for (j, [i, k, l]) in CUBIC_TERMS3.into_iter().enumerate() {
                    a[10 + j].push(sw * (u[i] * u[k] * u[l]));
                    ab[10 + j].push(sb.mul(ub[i].mul(ub[k]).mul(ub[l])));
                }
            }
        }
        let qr = Qr::build(a, ab, &weights)?;
        let mut map = qr.map;
        for (i, row) in map.iter_mut().enumerate() {
            let scale = match i {
                0 => 1.,
                1..=3 => h,
                4..=9 => h * h,
                _ => h * h * h,
            };
            for x in row.iter_mut() {
                *x /= scale;
            }
            if row.iter().any(|x| !x.is_finite()) {
                return Err(FitError3::NonFinite);
            }
        }
        let quality = FitQuality3 {
            samples: n,
            rank: p,
            h,
            scales: qr.scales,
            permutation: qr.permutation,
            positive_diagonal: qr.diagonal,
            kappa1_r: qr.condition,
            inverse_r_norm1: qr.inverse_norm,
            kappa1_bounds: qr.condition_bounds,
            pivot_ratio_bounds: qr.pivot_ratio_bounds,
            coefficient_l1: map
                .iter()
                .map(|r| r.iter().map(|x| x.abs()).sum())
                .collect(),
        };
        Ok(Self {
            order,
            quality,
            samples,
            weights,
            triangular: qr.triangular,
            map,
            metric_radius_factor: metric.map(|(_, factor)| factor),
        })
    }

    /// All values as words for [`Self::read`]. The identities of the sampled
    /// cells are left out.
    pub(super) fn write(&self, out: &mut Vec<f64>) {
        out.push(match self.order {
            FitOrder3::Linear => 1.,
            FitOrder3::Quadratic => 2.,
            FitOrder3::Cubic => 3.,
        });
        let some = |out: &mut Vec<f64>, value: Option<f64>| {
            out.extend([f64::from(u8::from(value.is_some())), value.unwrap_or(0.)]);
        };
        let list = |out: &mut Vec<f64>, values: &[f64]| {
            out.push(values.len() as f64);
            out.extend(values);
        };
        some(out, self.metric_radius_factor);
        let areas = self.samples.iter().any(|s| s.face_area.is_some());
        out.push(f64::from(u8::from(areas)));
        for sample in &self.samples {
            out.extend(sample.key.image.0.map(|v| v as f64));
            out.extend(sample.displacement);
            if areas {
                some(out, sample.face_area);
            }
        }
        list(out, &self.weights);
        for table in [&self.triangular, &self.map] {
            out.push(table.len() as f64);
            table.iter().for_each(|row| list(out, row));
        }
        let q = &self.quality;
        out.extend([q.samples as f64, q.rank as f64, q.h]);
        let permutation: Vec<_> = q.permutation.iter().map(|&i| i as f64).collect();
        for values in [
            &q.scales,
            &permutation,
            &q.positive_diagonal,
            &q.coefficient_l1,
        ] {
            list(out, values);
        }
        out.extend([q.kappa1_r, q.inverse_r_norm1]);
        out.extend(q.kappa1_bounds);
        out.extend(q.pivot_ratio_bounds);
    }

    pub(super) fn read(words: &mut Words<'_>, owners: &[CellId]) -> Option<Self> {
        fn some(words: &mut Words<'_>) -> Option<Option<f64>> {
            let [present, value] = words.floats()?;
            Some((present != 0.).then_some(value))
        }
        fn list(words: &mut Words<'_>) -> Option<Vec<f64>> {
            let count = words.index()?;
            words.take(count).map(<[f64]>::to_vec)
        }
        fn table(words: &mut Words<'_>) -> Option<Vec<Vec<f64>>> {
            (0..words.index()?).map(|_| list(words)).collect()
        }
        let order = match words.index()? {
            1 => FitOrder3::Linear,
            2 => FitOrder3::Quadratic,
            3 => FitOrder3::Cubic,
            _ => return None,
        };
        let metric_radius_factor = some(words)?;
        let areas = words.index()? != 0;
        let samples = owners.iter().map(|&owner| {
            Some(StencilSample3 {
                key: SampleKey3 {
                    owner,
                    image: Image3(words.floats()?.map(|v: f64| v as i64)),
                },
                displacement: words.floats()?,
                face_area: if areas { some(words)? } else { None },
            })
        });
        Some(Self {
            order,
            samples: samples.collect::<Option<_>>()?,
            weights: list(words)?,
            triangular: table(words)?,
            map: table(words)?,
            quality: FitQuality3 {
                samples: words.index()?,
                rank: words.index()?,
                h: words.float()?,
                scales: list(words)?,
                permutation: list(words)?.into_iter().map(|i| i as usize).collect(),
                positive_diagonal: list(words)?,
                coefficient_l1: list(words)?,
                kappa1_r: words.float()?,
                inverse_r_norm1: words.float()?,
                kappa1_bounds: words.floats()?,
                pivot_ratio_bounds: words.floats()?,
            },
            metric_radius_factor,
        })
    }

    pub fn samples(&self) -> &[StencilSample3] {
        &self.samples
    }
    /// Rows are in physical units. They act on sample-minus-baseline values.
    pub fn coefficients(&self) -> &[Vec<f64>] {
        &self.map
    }
    fn relative_coefficients(&self, y: &[f64]) -> Result<[f64; 20], FitError3> {
        if y.len() != self.samples.len() || y.iter().any(|x| !x.is_finite()) {
            return Err(FitError3::InvalidSample);
        }
        let base = y[0];
        let mut c = [0.; 20];
        for (v, row) in c.iter_mut().zip(&self.map) {
            *v = row.iter().zip(y).map(|(a, q)| a * (q - base)).sum();
        }
        if c.iter().all(|v| v.is_finite()) {
            Ok(c)
        } else {
            Err(FitError3::NonFinite)
        }
    }

    /// Full physical coefficients of a cubic fit, including its restored
    /// intercept. The last ten rows follow `CUBIC_TERMS3`.
    pub fn apply_cubic(&self, y: &[f64]) -> Result<[f64; 20], FitError3> {
        if self.order != FitOrder3::Cubic {
            return Err(FitError3::InvalidSample);
        }
        let mut c = self.relative_coefficients(y)?;
        c[0] += y[0];
        if c[0].is_finite() {
            Ok(c)
        } else {
            Err(FitError3::NonFinite)
        }
    }

    pub fn apply(&self, y: &[f64]) -> Result<ScalarJet3, FitError3> {
        let c = self.relative_coefficients(y)?;
        let base = y[0];
        let mut residual = 0.;
        let mut sum_w = 0.;
        for ((sample, &q), &sw) in self.samples.iter().zip(y).zip(&self.weights) {
            let d = sample.displacement;
            let mut prediction = basis(d)
                .iter()
                .zip(&c[..10])
                .map(|(x, v)| x * v)
                .sum::<f64>();
            if self.order == FitOrder3::Cubic {
                prediction += CUBIC_TERMS3
                    .iter()
                    .zip(&c[10..])
                    .map(|(&[i, j, k], v)| (d[i] * d[j] * d[k]) * v)
                    .sum::<f64>();
            }
            let r = (q - base) - prediction;
            residual += (sw * r).powi(2);
            sum_w += sw * sw;
        }
        let value = base + c[0];
        let rms = (residual / sum_w).sqrt();
        if !value.is_finite() || !rms.is_finite() {
            return Err(FitError3::NonFinite);
        }
        Ok(ScalarJet3 {
            value,
            gradient: [c[1], c[2], c[3]],
            hessian: (self.order != FitOrder3::Linear).then_some([
                [c[4], c[7], c[8]],
                [c[7], c[5], c[9]],
                [c[8], c[9], c[6]],
            ]),
            weighted_rms_residual: rms,
        })
    }
}

impl SampleKey3 {
    pub fn from_words(namespace: u64, counter: u64, image: Image3) -> Self {
        Self {
            owner: CellId::new(galaxy_types::EntityId::new(namespace, counter)),
            image,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn error_codes_name_their_error() {
        for (code, &error) in FitError3::ALL.iter().enumerate() {
            assert_eq!(usize::from(error.code()), code);
            assert_eq!(FitError3::from_code(code as u8), Some(error));
        }
    }
}
