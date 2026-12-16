//! Only the ranks with an incident cell retain the last flux sample.
//! Migrate swept volumes, areas and sampled tensors with that flux.
use super::*;
use stage::routing::Incident;

// One left-cell writer per face for native output or changing subscribers.
pub(super) type History = [f64; 38];
pub(super) type Records = (Vec<FaceSample>, Vec<metric::MetricRow>);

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
    row[2] = f64::from(h.face_cursor[j]);
    row[3] = f64::from(s.midpoint_tick);
    row[4..10].copy_from_slice(&s.flux);
    row[10..].copy_from_slice(&metric.row(k));
    Ok(row)
}

pub(super) fn decode(
    h: &Hierarchy,
    metric: &MovingMetric,
    j: usize,
    r: &History,
) -> Result<(FaceSample, metric::MetricRow)> {
    let [l, right] = h.schedule.faces[j];
    let bin = if metric.synchronous_planes {
        h.schedule.finest
    } else {
        h.schedule.bins[l].max(h.schedule.bins[right])
    };
    let stride = h.clock.ticks() >> bin;
    let cursor = h.face_cursor[j];
    let midpoint = if h.tick - cursor >= stride / 2 {
        cursor + stride / 2
    } else {
        cursor.saturating_sub(stride / 2)
    };
    if r[0] != j as f64
        || r[1] != f64::from(h.tick)
        || r[2] != f64::from(h.face_cursor[j])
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
        let mut samples = Vec::with_capacity(h.schedule.faces.len());
        let mut measures = Vec::with_capacity(h.schedule.faces.len());
        for (j, &[left, _]) in h.schedule.faces.iter().enumerate() {
            let (sample, measure) = decode(h, metric, j, &readers[left].floats()?)?;
            samples.push(sample);
            measures.push(measure);
        }
        Ok((samples, measures))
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
            let incident = Incident::new(&h.schedule.faces, old, rank);
            if h.face_sample.len() != incident.ordinals.len() {
                return Err("incomplete opening sample set".into());
            }
            metric.retire(old, rank)?;
            Ok(incident)
        })();
        layout.agree(&[u8::from(checked.is_ok()), u8::from(same)])?;
        let incident = checked?;
        if !same {
            let (samples, measures) =
                Self::transfer_faces(layout, h, metric, &incident, old, self)?;
            metric.migrate_supports(layout, h, old, &self.owner)?;
            h.face_sample = samples;
            metric.replace(measures);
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
        let faces = &h.schedule.faces;
        // A continuing right-hand subscriber already has the exact row.
        let sources = faces.iter().map(|&[l, _]| owners[l]).collect();
        let needs = faces.iter().enumerate().flat_map(|(j, &[l, r])| {
            [next.owner[l], next.owner[r]]
                .into_iter()
                .filter(move |&rank| rank != owners[r] || rank == owners[l])
                .map(move |rank| (j, rank))
        });
        let plan = HaloPlan::new(sources, needs)?;
        let mut rows = layout.halo_rows("moving-history", &plan, |j| encode(h, metric, old, j))?;
        let checked = (|| -> Result<_> {
            let mut out = Vec::with_capacity(new.ordinals.len());
            for &j in &new.ordinals {
                if plan.wanted(j, layout.rank()) {
                    let row = rows.remove(&j).ok_or("missing moving flux history")?;
                    let sample = decode(h, metric, j, &row)?;
                    if old.slot(j).is_some()
                        && row.map(f64::to_bits) != encode(h, metric, old, j)?.map(f64::to_bits)
                    {
                        return Err("changed retained moving flux".into());
                    }
                    out.push(sample);
                } else {
                    let k = old.slot(j).ok_or("lost moving flux subscription")?;
                    out.push((h.face_sample[k], metric.row(k)));
                }
            }
            if !rows.is_empty() {
                return Err("unexpected moving flux history".into());
            }
            Ok(out.into_iter().unzip())
        })();
        layout.agree(&[u8::from(checked.is_ok())])?;
        checked
    }
}
