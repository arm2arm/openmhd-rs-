//! Integrate accepted Heun rates on the exact tick bins of a frozen trajectory.
use super::{FaceExposure3, FaceKey3, GeometryEpoch3, HeunFaceLedger3, Result};
use moving_mesh::three_d::kinetic::clock::{DyadicClock3, HeunInterval3};

#[derive(Clone, Copy, Debug)]
pub(super) struct EventLedgerTime3 {
    parent: GeometryEpoch3,
    clock: DyadicClock3,
    begin: u32,
    end: u32,
    roundoff: [f64; 2],
}

#[derive(Clone, Copy, Debug, Default)]
pub struct EventFaceBin3 {
    /// Signed physical flux, absolute net flux and area with the actual Heun weight.
    pub physical: FaceExposure3,
    /// The same interpolated rate scaled by the dyadic tag duration, with
    /// that duration rounded once for this floating-point diagnostic.
    pub tag_weighted: FaceExposure3,
    /// The accepted corrector GCL exchange allocated uniformly on its own interval.
    pub gcl_exchange: [f64; 8],
    /// Signed enclosure of h_arg minus the exact duration of the complete step.
    pub step_roundoff: [f64; 2],
    /// Upper bound on the clock-weight contribution to each bin integral.
    /// Applies to both signed and absolute net flux.
    pub flux_clock_bound: [f64; 8],
    pub area_clock_bound: f64,
}

impl HeunFaceLedger3 {
    pub(in crate::moving3) fn on_clock(
        mut self,
        clock: DyadicClock3,
        step: HeunInterval3,
        parent: GeometryEpoch3,
    ) -> Result<Self> {
        let (begin, end) = (step.begin.tick, step.end.tick);
        if clock.interval(begin, end)? != step
            || self.start.to_bits() != step.begin.time_arg.to_bits()
            || self.end.to_bits() != step.end.time_arg.to_bits()
            || self.dt.to_bits() != step.step_arg.to_bits()
        {
            return Err("event tags do not identify the accepted physical step".into());
        }
        self.event = Some(EventLedgerTime3 {
            parent,
            clock,
            begin,
            end,
            roundoff: clock.step_roundoff(begin, end)?,
        });
        Ok(self)
    }

    /// Integrate one canonical face over a subinterval identified by macro-clock
    /// ticks. A positive bin uses its own integer width even when its absolute
    /// timestamps lose precision. Missing faces have zero sampled rate.
    pub fn exposure_ticks(&self, key: FaceKey3, begin: u32, end: u32) -> Result<EventFaceBin3> {
        let time = self.event.ok_or("face ledger has no event clock")?;
        if !(time.begin <= begin && begin <= end && end <= time.end) {
            return Err("tick bin outside accepted event step".into());
        }
        let mut bin = EventFaceBin3 {
            step_roundoff: time.roundoff,
            ..EventFaceBin3::default()
        };
        let Some(face) = self.faces.get(&key) else {
            return Ok(bin);
        };
        if begin == end {
            return Ok(bin);
        }
        let span = f64::from(time.end - time.begin);
        let from = f64::from(begin - time.begin) / span;
        let to = f64::from(end - time.begin) / span;
        let share = f64::from(end - begin) / span;
        bin.physical = self.integrate_fraction(key, from, to, self.dt * share)?;
        let tag_duration = time.clock.stage(end - begin)?.elapsed_arg;
        bin.tag_weighted = self.integrate_fraction(key, from, to, tag_duration)?;
        bin.gcl_exchange = face.gcl_exchange.map(|x| share * x);
        // On every part of a linear segment, its absolute height is at most
        // the larger absolute endpoint. Round the two nonnegative products
        // outward so the bound still encloses subnormal contributions.
        let share_upper = if end - begin == time.end - time.begin {
            1.
        } else {
            f64::from_bits(share.to_bits() + 1)
        };
        let magnitude = time.roundoff[0].abs().max(time.roundoff[1].abs());
        let duration_bound = product_upper(magnitude, share_upper);
        bin.flux_clock_bound = std::array::from_fn(|k| {
            product_upper(
                duration_bound,
                face.old.rate[k].abs().max(face.predictor.rate[k].abs()),
            )
        });
        bin.area_clock_bound =
            product_upper(duration_bound, face.old.area.max(face.predictor.area));
        if !bin.area_clock_bound.is_finite()
            || !bin
                .flux_clock_bound
                .iter()
                .chain(&bin.gcl_exchange)
                .all(|v| v.is_finite())
        {
            return Err("nonfinite event-bin bound or correction".into());
        }
        Ok(bin)
    }

    /// Compare the coarse and fine samples for a single face on the complete
    /// fine step. Both branches must originate from the same in-memory state
    /// and use the same immutable clock. The fine interval must be nested.
    pub fn on_finer_event_bin(&self, fine: &Self, key: FaceKey3) -> Result<[EventFaceBin3; 2]> {
        let coarse_tag = self.event.ok_or("coarse ledger has no event clock")?;
        let fine_tag = fine.event.ok_or("fine ledger has no event clock")?;
        if coarse_tag.parent != fine_tag.parent || coarse_tag.clock != fine_tag.clock {
            return Err("incompatible frozen event branches".into());
        }
        Ok([
            self.exposure_ticks(key, fine_tag.begin, fine_tag.end)?,
            fine.exposure_ticks(key, fine_tag.begin, fine_tag.end)?,
        ])
    }
}

fn product_upper(x: f64, y: f64) -> f64 {
    if x == 0. || y == 0. {
        return 0.;
    }
    let product = x * y;
    if x == 1. || y == 1. || product.is_infinite() {
        product
    } else {
        f64::from_bits(product.to_bits() + 1)
    }
}
