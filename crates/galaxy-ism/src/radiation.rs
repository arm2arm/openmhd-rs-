//! Homogeneous, opt-in radiation histories for cosmological source steps.
//! The immutable history is shared by trial states. No raw rates enter a
//! restart, a diagnostic string or a public identity.
use crate::photo::{PhotoRates, UvError, UvTable};
use libm::{exp10, log10};
use sha2::{Digest, Sha256};
use std::sync::Arc;

/// Policy before the first illuminated interval, in increasing cosmic time.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Before {
    /// Refuse starts outside the tabulated range.
    Reject,
    /// Explicit unilluminated prehistory, including the step ending at onset.
    Dark,
}

/// A synthetic control. Values have the same units as the reader, per atom.
const FIXTURE: &[u8] = b"0 1e-14 6e-15 2e-16 4e-26 5e-26 4e-27
0.25 1e-13 6e-14 2e-15 4e-25 5e-25 4e-26
0.50 4e-13 2.4e-13 8e-15 1.6e-24 2e-24 1.6e-25
0.75 1e-13 6e-14 2e-15 4e-25 5e-25 4e-26
1.0 1e-18 6e-19 2e-20 4e-30 5e-30 4e-31
";

/// Maximum width in log10(1+z) in an illuminated interval.
const WIDTH: f64 = 0.005;

/// The historical zero-UV model and two explicitly named table choices.
#[derive(Clone, Default)]
pub struct Background(Option<Arc<History>>);

struct History {
    table: UvTable,
    before: Before,
    label: &'static str,
    digest: [u8; 32],
    identity: [u8; 32],
    max_dex: f64,
    // In order of increasing a. Each entry holds the opening scale factor
    // and the largest allowed ratio of closing to opening scale factor.
    segments: Vec<(f64, f64)>,
}

impl Background {
    /// Historical C3 source with evolving CMB and no external UV.
    pub fn zero() -> Self {
        Self::default()
    }

    /// Public five-knot test only. Dark through a=0.1.
    pub fn synthetic(max_dex: f64) -> Result<Self, UvError> {
        Self::new(
            UvTable::synthetic(FIXTURE, 5, 4.)?,
            FIXTURE,
            "synthetic-v1",
            Before::Dark,
            max_dex,
        )
    }

    /// The caller supplies the registered effective FG20 member in private.
    /// No amplitude rescaling and no extra reionization heat pulse.
    pub fn fg20(bytes: &[u8], before: Before, max_dex: f64) -> Result<Self, UvError> {
        Self::new(
            UvTable::fg20(bytes)?,
            bytes,
            "fg20-effective-default",
            before,
            max_dex,
        )
    }

    fn new(
        table: UvTable,
        bytes: &[u8],
        label: &'static str,
        before: Before,
        max_dex: f64,
    ) -> Result<Self, UvError> {
        if !(0.0001..=0.25).contains(&max_dex) {
            return Err(UvError::InvalidQuery);
        }
        let digest: [u8; 32] = Sha256::digest(bytes).into();
        let mut hash = Sha256::new();
        hash.update(b"C3UV1/log10-rates/right-endpoint/unscaled/cmb-once/ionized-zero-z0/");
        hash.update(label);
        hash.update([u8::from(before == Before::Dark)]);
        hash.update(digest);
        hash.update(WIDTH.to_le_bytes());
        hash.update(max_dex.to_le_bytes());

        let mut segments = Vec::new();
        for (index, pair) in table.knots().windows(2).enumerate().rev() {
            let left = table.node(index)?;
            let right = table.node(index + 1)?;
            let changes = |r: PhotoRates| r.ionization.into_iter().chain(r.heating);
            let jump = changes(left)
                .zip(changes(right))
                .map(|(x, y)| (log10(x) - log10(y)).abs())
                .fold(0., f64::max);
            let dq = (pair[1] - pair[0]) * (max_dex / jump.max(max_dex));
            segments.push((exp10(pair[1]).recip(), exp10(WIDTH.min(dq))));
        }
        Ok(Self(Some(Arc::new(History {
            table,
            before,
            label,
            digest,
            identity: hash.finalize().into(),
            max_dex,
            segments,
        }))))
    }

    /// Inclusive end of the optional dark prehistory. A continuous cooling
    /// interpolant must not smear an imposed switch across a redshift bin.
    pub fn dark_through(&self) -> Option<f64> {
        self.0
            .as_ref()
            .and_then(|h| (h.before == Before::Dark).then_some(h.segments[0].0))
    }

    /// All zeros is reserved for the historical checkpoint layout.
    pub fn identity(&self) -> [u8; 32] {
        self.0.as_ref().map_or([0; 32], |h| h.identity)
    }

    /// Public provenance without an input location or rate samples.
    pub fn receipt(&self) -> Option<String> {
        let h = self.0.as_ref()?;
        let policy = match h.before {
            Before::Reject => "reject",
            Before::Dark => "dark-through-onset",
        };
        let hex = |bytes: [u8; 32]| format!("{:x}", <sha2::digest::Output<Sha256>>::from(bytes));
        Some(format!(
            "C3UV1 {} {} {} {} {} {} log10-rates right-endpoint unscaled cmb-once ionized-zero-z0",
            h.label,
            policy,
            h.max_dex,
            WIDTH,
            hex(h.digest),
            hex(h.identity),
        ))
    }

    /// Physical rates at the accepted scale factor. The CMB remains a
    /// separate, signed term evaluated at the same epoch.
    pub fn rates_at(&self, a: f64) -> Result<PhotoRates, UvError> {
        valid_epoch(a)?;
        let Some(h) = &self.0 else {
            return Ok(PhotoRates::ZERO);
        };
        let onset = h.segments[0].0;
        if a <= onset && h.before == Before::Dark {
            return Ok(PhotoRates::ZERO);
        }
        if a < onset {
            return Err(UvError::OutOfRange);
        }
        if let Ok(index) = h.segments.binary_search_by(|s| s.0.total_cmp(&a)) {
            return h.table.node(h.segments.len() - index);
        }
        Ok(h.table.at_redshift(a.recip() - 1.)?.rates)
    }

    /// Bound a whole coupled step before gravity, hydrodynamics or any draw.
    /// Stop at each knot and bound all six logarithmic changes on its segment.
    pub fn limit(&self, start: f64, requested: f64) -> Result<f64, UvError> {
        valid_epoch(start)?;
        valid_epoch(requested)?;
        if requested <= start {
            return Err(UvError::InvalidQuery);
        }
        let Some(h) = &self.0 else {
            return Ok(requested);
        };
        let next = h.segments.partition_point(|s| s.0 <= start);
        let boundary = h.segments.get(next).map_or(1., |s| s.0);
        if next == 0 {
            return match h.before {
                Before::Dark => Ok(requested.min(boundary)),
                Before::Reject => Err(UvError::OutOfRange),
            };
        }
        let limit = start * h.segments[next - 1].1;
        // A rounded product within a few ulps of a knot should not force
        // another coupled step of effectively zero duration.
        let stop = if limit >= boundary * (1. - 32. * f64::EPSILON) {
            boundary
        } else {
            limit
        };
        Ok(requested.min(stop))
    }
}

fn valid_epoch(a: f64) -> Result<(), UvError> {
    if !a.is_finite() {
        Err(UvError::InvalidQuery)
    } else if a <= 0. || a > 1. || !a.recip().is_finite() {
        Err(UvError::OutOfRange)
    } else {
        Ok(())
    }
}
