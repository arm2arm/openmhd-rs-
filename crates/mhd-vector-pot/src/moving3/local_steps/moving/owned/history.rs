//! Only the ranks with an incident cell retain the last flux sample.
//! Migrate swept volumes, areas and sampled tensors with that flux.
use super::*;
use stage::routing::Incident;

// One left-cell writer per face for native output or changing subscribers.
pub(super) type History = [f64; 38];
/// Build all three parallel arrays in one subscriber order. Publish
/// them only after the collective validation of a transfer succeeds.
pub(super) struct Records {
    samples: Vec<FaceSample>,
    cursors: Vec<u32>,
    measures: Vec<metric::MetricRow>,
}

impl Records {
    pub(super) fn with_capacity(len: usize) -> Self {
        Self {
            samples: Vec::with_capacity(len),
            cursors: Vec::with_capacity(len),
            measures: Vec::with_capacity(len),
        }
    }

    pub(super) fn push(&mut self, (sample, cursor, measure): (FaceSample, u32, metric::MetricRow)) {
        self.samples.push(sample);
        self.cursors.push(cursor);
        self.measures.push(measure);
    }

    pub(super) fn install(self, h: &mut Hierarchy) -> Vec<metric::MetricRow> {
        h.face_cursor = self.cursors;
        h.face_sample = self.samples;
        self.measures
    }
}

pub(super) fn encode(
    h: &Hierarchy,
    metric: &MovingMetric,
    incident: &Incident,
    j: usize,
) -> std::result::Result<History, String> {
    let k = incident.slot(j).ok_or("missing owned flux sample")?;
    let s = &h.face_sample[k];
    if s.post_shock_right.is_some() {
        return Err("unexpected dual-energy face history".into());
    }
    let mut row = [0.; 38];
    row[0] = j as f64;
    row[1] = f64::from(h.tick);
    row[2] = f64::from(h.face_cursor[k]);
    row[3] = f64::from(s.midpoint_tick);
    row[4..10].copy_from_slice(&s.flux);
    row[10..].copy_from_slice(&metric.row(k));
    Ok(row)
}

pub(super) fn decode(
    h: &Hierarchy,
    metric: &MovingMetric,
    j: usize,
    pair: [usize; 2],
    r: &History,
) -> Result<(FaceSample, u32, metric::MetricRow)> {
    // A new subscriber has no previous cursor. Reconstruct the expected
    // phase independently of the sender, including the opening tick.
    let ticks = h.clock.ticks();
    let stride = h
        .schedule
        .face_stride(pair, ticks, metric.synchronous_planes);
    let cursor = h.tick - h.tick % stride;
    let offset = h.schedule.sample_offset(stride, ticks);
    let midpoint = if h.tick >= offset {
        (h.tick - offset) / stride * stride + stride / 2
    } else {
        0
    };
    if r[0] != j as f64
        || r[1] != f64::from(h.tick)
        || r[2] != f64::from(cursor)
        || r[3] != f64::from(midpoint)
        || r[9] != 0.
        || !r.iter().all(|v| v.is_finite())
    {
        return Err("invalid moving flux history".into());
    }
    Ok((
        FaceSample {
            midpoint_tick: r[3] as u32,
            flux: r[4..10].try_into().unwrap(),
            post_shock_right: None,
        },
        cursor,
        r[10..].try_into().unwrap(),
    ))
}

impl CellMap {
    pub(super) fn write_left(
        &self,
        h: &Hierarchy,
        metric: &MovingMetric,
        i: usize,
        w: &mut Encoder,
    ) -> std::result::Result<(), String> {
        if let Some(set) = &self.incident {
            for &j in set.left(i) {
                w.floats(&encode(h, metric, set, j)?);
            }
        }
        Ok(())
    }

    pub(super) fn restore_faces(
        &self,
        h: &Hierarchy,
        metric: &MovingMetric,
        readers: &mut [Decoder<'_>],
    ) -> Result<Records> {
        let mut records = Records::with_capacity(h.schedule.faces.len());
        for (j, pair) in h.schedule.faces.pairs().enumerate() {
            records.push(decode(h, metric, j, pair, &readers[pair[0]].floats()?)?);
        }
        Ok(records)
    }

    pub(super) fn migrate_faces<L: Layout>(
        &self,
        layout: &L,
        h: &Hierarchy,
        metric: &MovingMetric,
        next: &Self,
    ) -> Result<Option<Records>> {
        let Some(old) = &self.incident else {
            return Ok(None);
        };
        Ok(Some(Self::transfer_faces(
            layout,
            h,
            metric,
            old,
            &self.owner,
            next,
        )?))
    }

    pub(in super::super::super) fn install_opening<L: Layout>(
        &self,
        layout: &L,
        h: &mut Hierarchy,
        metric: &mut MovingMetric,
        old: &[usize],
    ) -> Result<()> {
        let rank = layout.rank();
        let same = old == self.owner;
        let checked = (|| -> Result<_> {
            if h.tick != 0 || old.len() != self.owner.len() {
                return Err("invalid moving opening cut".into());
            }
            let incident = h.schedule.faces.incident(old, rank)?;
            if h.face_sample.len() != incident.ordinals.len()
                || h.face_cursor.len() != incident.ordinals.len()
            {
                return Err("incomplete opening sample set".into());
            }
            metric.retire(old, rank)?;
            Ok(incident)
        })();
        layout.agree(&[u8::from(checked.is_ok()), u8::from(same)])?;
        let incident = checked?;
        if !same {
            let records = Self::transfer_faces(layout, h, metric, &incident, old, self)?;
            metric.migrate_supports(layout, h.tick, &h.schedule.faces, old, &self.owner)?;
            metric.replace(records.install(h));
        }
        Ok(())
    }

    fn transfer_faces<L: Layout>(
        layout: &L,
        h: &Hierarchy,
        metric: &MovingMetric,
        old: &Incident,
        owners: &[usize],
        next: &Self,
    ) -> Result<Records> {
        let new = next
            .incident
            .as_ref()
            .ok_or("missing migration subscribers")?;
        // A continuing right-hand subscriber already has the exact row.
        let faces = &h.schedule.faces;
        let rank = layout.rank();
        let produce = |j| encode(h, metric, old, j);
        let mut rows = if layout.local_face_routes() {
            let jobs = faces
                .pairs()
                .map(|[l, r]| ([owners[l], owners[r]], [next.owner[l], next.owner[r]]));
            let plan = RowRoutes::handoff(rank, layout.ranks().get(), jobs);
            layout.agree(&[u8::from(plan.is_ok())])?;
            layout.face_rows("moving-history", &plan?, produce)?
        } else {
            let sources = faces.pairs().map(|[l, _]| owners[l]).collect();
            let needs = faces.pairs().enumerate().flat_map(|(j, [l, r])| {
                [next.owner[l], next.owner[r]]
                    .into_iter()
                    .filter(move |&dst| dst != owners[r] || dst == owners[l])
                    .map(move |dst| (j, dst))
            });
            let plan = HaloPlan::new(sources, needs)?;
            layout.halo_rows("moving-history", &plan, produce)?
        };
        let checked = (|| -> Result<_> {
            let mut out = Records::with_capacity(new.ordinals.len());
            // A second traversal of the immutable catalogue verifies every
            // receiver independently of the transport, with no global array.
            let mut subscribed = new.ordinals.iter().copied();
            let mut count = 0;
            for (j, pair @ [l, r]) in faces.pairs().enumerate() {
                count += 1;
                if next.owner[l] != rank && next.owner[r] != rank {
                    continue;
                }
                if subscribed.next() != Some(j) {
                    return Err("wrong migrating face subscription".into());
                }
                if owners[r] != rank || owners[l] == rank {
                    let row = rows.remove(&j).ok_or("missing moving flux history")?;
                    let sample = decode(h, metric, j, pair, &row)?;
                    if old.slot(j).is_some()
                        && row.map(f64::to_bits) != encode(h, metric, old, j)?.map(f64::to_bits)
                    {
                        return Err("changed retained moving flux".into());
                    }
                    out.push(sample);
                } else {
                    let k = old.slot(j).ok_or("lost moving flux subscription")?;
                    out.push((h.face_sample[k], h.face_cursor[k], metric.row(k)));
                }
            }
            if count != faces.len() || subscribed.next().is_some() || !rows.is_empty() {
                return Err("unexpected moving flux history".into());
            }
            Ok(out)
        })();
        layout.agree(&[u8::from(checked.is_ok())])?;
        checked
    }
}
