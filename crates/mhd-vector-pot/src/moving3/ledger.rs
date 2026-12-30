//! Time-resolved exposure of the numerical face flux on accepted periodic Heun steps.
mod entropy;
pub use entropy::{CellEntropy3, FaceEntropy3, FaceEntropyLedger3};
mod momentum;
pub use momentum::{FaceMomentum3, HeunMomentumLedger3, MomentumRate3};
mod ticks;
use super::{AcceptedStages, Result};
use moving_mesh::three_d::{
    FaceKey3, GeometryEpoch3, operator_mesh::CellId, sweeps::SharedSweeps3,
};
use std::collections::BTreeMap;
pub use ticks::EventFaceBin3;

/// A missing endpoint face has zero sampled rate. Its real owner states still
/// enter the swept-volume correction through SharedSweeps3::exchanges.
pub fn integrated_fluxes<'a>(
    keys: impl Iterator<Item = &'a FaceKey3>,
    old: &BTreeMap<FaceKey3, [f64; 8]>,
    predicted: Option<&BTreeMap<FaceKey3, [f64; 8]>>,
    dt: f64,
) -> BTreeMap<FaceKey3, [f64; 8]> {
    let keys: Vec<_> = keys.collect();
    let rows = integrated_rows(keys.iter().copied(), old, predicted, dt);
    keys.into_iter().copied().zip(rows).collect()
}

/// [`integrated_fluxes`] as rows in the order of `keys`.
pub fn integrated_rows<'a, const N: usize>(
    keys: impl Iterator<Item = &'a FaceKey3>,
    old: &BTreeMap<FaceKey3, [f64; N]>,
    predicted: Option<&BTreeMap<FaceKey3, [f64; N]>>,
    dt: f64,
) -> Vec<[f64; N]> {
    let mut old = Aligned::new(old);
    let mut predicted = predicted.map(Aligned::new);
    keys.map(|key| {
        let initial = old.get(key).unwrap_or([0.; N]);
        let rate = match predicted.as_mut() {
            None => initial,
            Some(stage) => super::add(initial, stage.get(key).unwrap_or([0.; N])).map(|x| 0.5 * x),
        };
        rate.map(|x| dt * x)
    })
    .collect()
}

/// Map lookups for a sequence of keys. Ascending keys advance one merged
/// pass over the map; any other key falls back to an ordinary lookup.
pub(super) struct Aligned<'a, K, V> {
    map: &'a BTreeMap<K, V>,
    entries: std::iter::Peekable<std::collections::btree_map::Iter<'a, K, V>>,
    last: Option<&'a K>,
}

impl<'a, K: Ord, V: Copy> Aligned<'a, K, V> {
    pub(super) fn new(map: &'a BTreeMap<K, V>) -> Self {
        Self {
            map,
            entries: map.iter().peekable(),
            last: None,
        }
    }

    pub(super) fn get(&mut self, key: &'a K) -> Option<V> {
        if self.last.is_some_and(|last| key <= last) {
            return self.map.get(key).copied();
        }
        self.last = Some(key);
        while self.entries.next_if(|&(k, _)| k < key).is_some() {}
        self.entries.next_if(|&(k, _)| k == key).map(|(_, v)| *v)
    }
}

/// Rates include face area, and are oriented outward from the canonical left owner.
/// Components are mass, three momenta, energy and three completed induction fluxes.
#[derive(Clone, Copy, Debug, Default)]
pub struct FaceStageSample3 {
    /// Zero exactly when this face is absent from this geometry epoch.
    pub area: f64,
    pub rate: [f64; 8],
}

#[derive(Clone, Copy, Debug)]
pub struct HeunFaceExchange3 {
    pub old: FaceStageSample3,
    pub predictor: FaceStageSample3,
    /// Old-stage Euler quadrature and its GCL adjustment, in volume units.
    pub predictor_raw_swept_volume: f64,
    pub predictor_swept_volume_correction: f64,
    pub predictor_gcl_exchange: [f64; 8],
    /// Corrector's unadjusted trapezoidal swept volume.
    pub raw_swept_volume: f64,
    /// Full accepted step only, in volume units.
    pub swept_volume_correction: f64,
    /// Full accepted step only, in the same integrated units as the physical flux.
    pub gcl_exchange: [f64; 8],
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct FaceExposure3 {
    pub signed: [f64; 8],
    /// Integral of the absolute net rate, separately for each component.
    pub absolute_net: [f64; 8],
    /// Time integral of the sampled face area.
    pub area_time: f64,
}

#[derive(Debug)]
pub struct HeunFaceLedger3 {
    start: f64,
    end: f64,
    dt: f64,
    epochs: [GeometryEpoch3; 2],
    event: Option<ticks::EventLedgerTime3>,
    faces: BTreeMap<FaceKey3, HeunFaceExchange3>,
}

/// The correction of a sweep for zero physical transport, one row per face of
/// the sweep in key order.
fn correction_rows(
    sweep: &SharedSweeps3,
    old: &BTreeMap<CellId, [f64; 8]>,
    predicted: Option<&BTreeMap<CellId, [f64; 8]>>,
) -> Result<Vec<[f64; 8]>> {
    let rows = |q: &BTreeMap<CellId, [f64; 8]>| -> Result<Vec<_>> {
        if !q.keys().eq(sweep.owners()) {
            return Err("cell averages outside the sweep owners".into());
        }
        Ok(q.values().copied().collect())
    };
    let zero = vec![[0.; 8]; sweep.faces().len()];
    let predicted = predicted.map(rows).transpose()?;
    let exchange = sweep.exchange_rows(&zero, &rows(old)?, predicted.as_deref())?;
    Ok(exchange.faces)
}

impl HeunFaceLedger3 {
    pub(super) fn capture(s: AcceptedStages<'_>) -> Result<Self> {
        let first = s.old.geometry();
        let old = &s.old.staged;
        // Applying the actual sweep to zero physical transport gives the
        // independent correction, including the production self-image rule.
        let predictor_gcl = correction_rows(s.predictor_sweep, &old.averages, None)?;
        let corrector_gcl = correction_rows(s.sweep, &old.averages, Some(&s.rates.averages))?;
        let predictor_faces = s.predictor_sweep.faces().iter();
        let mut predictors = predictor_faces.zip(predictor_gcl).peekable();
        // One row per face of the sweep union, in key order.
        let mut rows = Vec::with_capacity(s.sweep.faces().len());
        for ((key, sweep), gcl_exchange) in s.sweep.faces().iter().zip(corrector_gcl) {
            // Both catalogs ascend, so one merged pass finds every face.
            while predictors.next_if(|((k, _), _)| *k < key).is_some() {}
            let ((_, predictor), predictor_gcl_exchange) = predictors
                .next_if(|((k, _), _)| *k == key)
                .ok_or("predictor face outside sweep union")?;
            rows.push(HeunFaceExchange3 {
                old: FaceStageSample3::default(),
                predictor: FaceStageSample3::default(),
                predictor_raw_swept_volume: predictor.raw,
                predictor_swept_volume_correction: predictor.correction,
                predictor_gcl_exchange,
                raw_swept_volume: sweep.raw,
                swept_volume_correction: sweep.correction,
                gcl_exchange,
            });
        }
        let stages = [(first, old), (s.endpoint, s.rates)];
        // A process with near faces has the rates at its own cells only.
        let counts = stages.map(|(mesh, _)| {
            let faces = 0..mesh.faces().len();
            faces.filter(|&j| mesh.is_own_face(j)).count()
        });
        if counts != stages.map(|(_, rates)| rates.face_flux.len()) {
            return Err("incomplete physical stage flux catalog".into());
        }
        // The sweep keeps the own faces as soon as one of the meshes is near.
        let own = stages.iter().find_map(|(mesh, _)| Some(mesh.near()?.own()));
        let swept = stages.map(|(mesh, _)| {
            let kept = |&j: &usize| own.as_ref().is_none_or(|own| mesh.face_touches(j, own));
            (0..mesh.faces().len()).filter(kept).count()
        });
        let mut fluxes = stages.map(|(_, rates)| Aligned::new(&rates.face_flux));
        let mut found = [0; 2];
        for ((key, row), sources) in s
            .sweep
            .faces()
            .keys()
            .zip(&mut rows)
            .zip(s.sweep.endpoint_faces())
        {
            for (side, sample) in [&mut row.old, &mut row.predictor].into_iter().enumerate() {
                if let Some(j) = sources[side] {
                    let face = stages[side].0.faces().get(j).filter(|f| f.key == *key);
                    found[side] += 1;
                    *sample = FaceStageSample3 {
                        area: face.ok_or("stage face outside sweep union")?.area,
                        rate: fluxes[side].get(key).ok_or("missing physical stage flux")?,
                    };
                }
            }
        }
        if found != swept {
            return Err("stage face outside sweep union".into());
        }
        let faces = s.sweep.faces().keys().copied().zip(rows).collect();
        Ok(Self {
            start: s.old.time,
            end: s.end_time,
            dt: s.dt,
            epochs: [first.epoch(), s.endpoint.epoch()],
            event: None,
            faces,
        })
    }

    /// The synchronized owner has only the union incident on its cells.
    /// Keep the native exposure and roundoff accounting on these rows.
    pub(super) fn incident(
        epochs: [GeometryEpoch3; 2],
        faces: BTreeMap<FaceKey3, HeunFaceExchange3>,
        clock: moving_mesh::three_d::kinetic::clock::DyadicClock3,
        interval: moving_mesh::three_d::kinetic::clock::HeunInterval3,
        parent: GeometryEpoch3,
    ) -> Result<Self> {
        Self {
            start: interval.begin.time_arg,
            end: interval.end.time_arg,
            dt: interval.step_arg,
            epochs,
            event: None,
            faces,
        }
        .on_clock(clock, interval, parent)
    }

    pub fn interval(&self) -> [f64; 2] {
        [self.start, self.end]
    }

    pub fn geometry_epochs(&self) -> [GeometryEpoch3; 2] {
        self.epochs
    }

    pub fn faces(&self) -> &BTreeMap<FaceKey3, HeunFaceExchange3> {
        &self.faces
    }

    /// Integrate the straight line through the two sampled physical rates
    /// over a bin contained in this step. An absent canonical image has zero exposure.
    /// The clock endpoints locate the bin and the original Heun dt weights it.
    pub fn exposure(&self, key: FaceKey3, start: f64, end: f64) -> Result<FaceExposure3> {
        if !(self.start <= start && start <= end && end <= self.end) {
            return Err("face exposure bin outside the accepted timestep".into());
        }
        if start == end {
            return Ok(FaceExposure3::default());
        }
        let span = self.end - self.start;
        let from = (start - self.start) / span;
        let to = (end - self.start) / span;
        let width = self.dt * ((end - start) / span);
        self.integrate_fraction(key, from, to, width)
    }

    fn integrate_fraction(
        &self,
        key: FaceKey3,
        from: f64,
        to: f64,
        width: f64,
    ) -> Result<FaceExposure3> {
        let mut result = FaceExposure3::default();
        let Some(face) = self.faces.get(&key) else {
            return Ok(result);
        };
        for k in 0..8 {
            let a = interpolate(face.old.rate[k], face.predictor.rate[k], from);
            let b = interpolate(face.old.rate[k], face.predictor.rate[k], to);
            (result.signed[k], result.absolute_net[k]) = linear_exposure(a, b, width);
        }
        let area_a = interpolate(face.old.area, face.predictor.area, from);
        let area_b = interpolate(face.old.area, face.predictor.area, to);
        result.area_time = width * area_a.midpoint(area_b);
        if !result
            .signed
            .iter()
            .chain(&result.absolute_net)
            .chain([&result.area_time])
            .all(|x| x.is_finite())
        {
            return Err("nonfinite face exposure".into());
        }
        Ok(result)
    }

    /// Split a comparison bin at every accepted step boundary in a single
    /// trajectory. The in-memory geometry epochs detect gaps and mixed branches.
    pub fn exposure_across(
        steps: &[Self],
        key: FaceKey3,
        start: f64,
        end: f64,
    ) -> Result<FaceExposure3> {
        let (Some(first), Some(last)) = (steps.first(), steps.last()) else {
            return Err("empty face ledger history".into());
        };
        if !(first.start <= start && start <= end && end <= last.end) {
            return Err("comparison bin outside the face ledger history".into());
        }
        if !steps
            .windows(2)
            .all(|p| p[0].end == p[1].start && p[0].epochs[1] == p[1].epochs[0])
        {
            return Err("disconnected face ledger history".into());
        }
        let mut total = [0.0_f64; 17];
        let mut residual = [0.0_f64; 17];
        for step in steps {
            let (a, b) = (start.max(step.start), end.min(step.end));
            if a >= b {
                continue;
            }
            let x = step.exposure(key, a, b)?;
            // Deterministic Neumaier sums retain small signed contributions between large cancellations.
            for (k, v) in x
                .signed
                .into_iter()
                .chain(x.absolute_net)
                .chain([x.area_time])
                .enumerate()
            {
                let prev = total[k];
                let next = prev + v;
                residual[k] += if prev.abs() >= v.abs() {
                    (prev - next) + v
                } else {
                    (v - next) + prev
                };
                total[k] = next;
            }
        }
        for (a, b) in total.iter_mut().zip(residual) {
            *a += b;
        }
        if !total.iter().all(|x| x.is_finite()) {
            return Err("nonfinite accumulated face exposure".into());
        }
        Ok(FaceExposure3 {
            signed: std::array::from_fn(|k| total[k]),
            absolute_net: std::array::from_fn(|k| total[8 + k]),
            area_time: total[16],
        })
    }
}

fn interpolate(a: f64, b: f64, fraction: f64) -> f64 {
    (1. - fraction) * a + fraction * b
}

fn linear_exposure(a: f64, b: f64, width: f64) -> (f64, f64) {
    let signed = width * a.midpoint(b);
    // The two triangles on either side of a zero have lengths proportional
    // to |a| and |b|. Scale by the larger height before taking the square.
    let absolute = if (a < 0. && b > 0.) || (a > 0. && b < 0.) {
        let largest = a.abs().max(b.abs());
        let ratio = a.abs().min(b.abs()) / largest;
        width * (largest * (0.5 * (1. + ratio * ratio) / (1. + ratio)))
    } else {
        signed.abs()
    };
    (signed, absolute)
}

#[cfg(test)]
mod tests {
    use super::{integrated_fluxes, interpolate, linear_exposure};
    use moving_mesh::three_d::{FaceKey3, Image3, fit::SampleKey3};
    use std::collections::BTreeMap;

    #[test]
    fn predictor_and_corrector_integrate_the_actual_face_key_union() {
        let id = |n| SampleKey3::from_words(17, n, Image3::ZERO).owner;
        let key = |image| FaceKey3::Interior {
            lo: id(1),
            hi: id(2),
            hi_image: Image3([image, 0, 0]),
        };
        let [birth, retained, death] = [-1, 0, 1].map(key);
        let old = BTreeMap::from([(retained, [2.; 8]), (death, [-4.; 8])]);
        let end = BTreeMap::from([(birth, [6.; 8]), (retained, [-2.; 8])]);
        let keys = [birth, retained, death];
        let p = integrated_fluxes(keys.iter(), &old, None, 0.25);
        let h = integrated_fluxes(keys.iter(), &old, Some(&end), 0.25);
        assert_eq!(
            [p[&birth], p[&retained], p[&death]],
            [[0.; 8], [0.5; 8], [-1.; 8]]
        );
        assert_eq!(
            [h[&birth], h[&retained], h[&death]],
            [[0.75; 8], [0.; 8], [-0.5; 8]]
        );
    }

    #[test]
    fn signed_cancellation_keeps_both_absolute_triangles() {
        // X(t)=3-4t, t in [0,1]. The positive and negative triangles
        // have areas 9/8 and 1/8, respectively.
        assert_eq!(linear_exposure(3., -1., 1.), (1., 1.25));
        assert_eq!(linear_exposure(-3., 1., 1.), (-1., 1.25));
        assert_eq!(linear_exposure(2., -2., 1.), (0., 1.));
        let middle = interpolate(3., -1., 0.5);
        let left = linear_exposure(3., middle, 0.5);
        let right = linear_exposure(middle, -1., 0.5);
        assert_eq!((left.0 + right.0, left.1 + right.1), (1., 1.25));
        assert_eq!(linear_exposure(-4., 0., 0.5), (-1., 1.));
    }

    #[test]
    fn large_finite_rates_do_not_overflow_the_zero_crossing_formula() {
        let a = f64::MAX;
        assert_eq!(linear_exposure(a, -a, 1.), (0., 0.5 * a));
        assert_eq!(linear_exposure(a, a, 0.25), (0.25 * a, 0.25 * a));
    }
}
