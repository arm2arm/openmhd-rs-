//! Independent Heun replay for the live changing-contact control.
use super::{MovingAdvance3, PeriodicMhd3, Result, Vec3};
use mhd_vector_pot::moving3::{
    event::{EventRefinementReport3, EventStep3},
    local_steps::MovingTransfers3,
};
use moving_mesh::three_d::FaceKey3;
use std::collections::{BTreeMap, BTreeSet};

#[derive(Default)]
struct Exposure {
    posts: usize,
    births: usize,
    deaths: usize,
    swept: f64,
    conserved: [f64; 5],
}

pub(super) struct Record {
    magnetic: Vec<Vec3>,
    opening: BTreeSet<FaceKey3>,
    replay: BTreeMap<FaceKey3, Exposure>,
}

impl Record {
    pub(super) fn new(state: &PeriodicMhd3) -> Self {
        Self {
            magnetic: state.field().to_vec(),
            opening: state.geometry().faces().iter().map(|f| f.key).collect(),
            replay: BTreeMap::new(),
        }
    }

    pub(super) fn observe(&mut self, level: u8, step: &EventStep3) {
        if level != EventRefinementReport3::FINEST_LEVEL {
            return;
        }
        // Never consult the integrated corrector rows used by the book.
        for (&key, face) in step.ledger.faces() {
            let item = self.replay.entry(key).or_default();
            item.posts += 1;
            item.births += usize::from(face.old.area == 0. && face.predictor.area > 0.);
            item.deaths += usize::from(face.old.area > 0. && face.predictor.area == 0.);
            item.swept += face.raw_swept_volume + face.swept_volume_correction;
            for k in 0..5 {
                item.conserved[k] += step.interval.endpoint_weight
                    * (face.old.rate[k] + face.predictor.rate[k])
                    + face.gcl_exchange[k];
            }
        }
    }

    pub(super) fn publish(
        self,
        index: usize,
        end: &PeriodicMhd3,
        events: &[MovingAdvance3],
        book: MovingTransfers3,
    ) -> Result<()> {
        // This prescribed fixture has one isolated event window and no
        // change of winding. Every other window contains only smooth ticks.
        let contact = matches!(events, [MovingAdvance3::Topology(_)]);
        let closing: BTreeSet<_> = end.geometry().faces().iter().map(|f| f.key).collect();
        let posts = if contact {
            if !self.replay.keys().eq(book.keys()) {
                return Err("wrong accepted contact inventory".into());
            }
            self.replay.values().map(|r| r.posts).sum::<usize>()
        } else {
            if !self.replay.is_empty()
                || self.opening != closing
                || !self.opening.iter().eq(book.keys())
            {
                return Err("wrong smooth transfer inventory".into());
            }
            let mut count = 0;
            for event in events {
                let MovingAdvance3::Tick(tick) = event else {
                    return Err("unexpected mixed event history".into());
                };
                count += tick.event.committed_faces;
            }
            count
        };
        if posts == 0 || posts != book.values().map(|r| r.posts).sum::<usize>() {
            return Err("wrong transfer count".into());
        }
        let mut worst = 0_f64;
        for (key, r) in &self.replay {
            let t = &book[key];
            if t.posts != r.posts || t.swept_volume != r.swept {
                return Err("contact count or swept volume".into());
            }
            for (x, y) in t.conserved.into_iter().zip(r.conserved) {
                let error = (x - y).abs();
                if !error.is_finite() || error > 1e-10 {
                    return Err("contact flux differs from Heun and GCL replay".into());
                }
                worst = worst.max(error);
            }
        }
        if self.magnetic.len() != end.field().len() {
            return Err("contact changed cell count".into());
        }
        println!(
            "TRANSFERS {index} {} {} {posts} {worst:.17e}",
            u8::from(contact),
            book.len()
        );
        for (i, (a, b)) in self.magnetic.into_iter().zip(end.field()).enumerate() {
            print!("MAGNETIC {i}");
            for x in a.into_iter().chain(*b) {
                print!(" {x:.17e}");
            }
            println!();
        }
        for (key, t) in book {
            let FaceKey3::Interior { lo, hi, hi_image } = key else {
                return Err("wall inside periodic contact".into());
            };
            let (left, right) = (lo.entity(), hi.entity());
            if left.namespace() != 7 || right.namespace() != 7 {
                return Err("unexpected owner namespace".into());
            }
            let [x, y, z] = hi_image.0;
            let (births, deaths) = self
                .replay
                .get(&key)
                .map_or((0, 0), |r| (r.births, r.deaths));
            print!(
                "FLOW {} {} {x} {y} {z} {} {} {} {births} {deaths} {:.17e}",
                left.counter(),
                right.counter(),
                t.posts,
                u8::from(self.opening.contains(&key)),
                u8::from(closing.contains(&key)),
                t.swept_volume
            );
            for v in t.conserved {
                print!(" {v:.17e}");
            }
            println!();
        }
        Ok(())
    }
}
