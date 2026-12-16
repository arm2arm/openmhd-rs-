//! Assemble a native restart only on its chosen writer.
use super::*;
use parallel::halo::HaloRows;

#[derive(Default)]
struct Output {
    cells: HaloRows<22>,
    faces: HaloRows<38>,
}

impl Output {
    fn gather<L: Layout>(layout: &L, t: &Trial, writer: usize) -> Result<Self> {
        let map = t.map.as_ref().ok_or("missing output ownership")?;
        let plan = |owners: Vec<usize>| {
            let needs = (0..owners.len()).map(|i| (i, writer));
            HaloPlan::new(owners, needs)
        };
        let cells = layout.halo_rows("output-cells", &plan(map.owner.clone())?, |i| {
            let slot = map.slot[i].ok_or("non-owner checkpoint request")?;
            Ok(pack(&t.h, i, slot))
        })?;
        let faces = if let Some(set) = &map.incident {
            let sources =
                t.h.schedule
                    .faces
                    .iter()
                    .map(|&[left, _]| map.owner[left])
                    .collect();
            layout.halo_rows("output-faces", &plan(sources)?, |j| {
                history::encode(&t.h, &t.metric, set, j)
            })?
        } else {
            HaloRows::new()
        };
        Ok(Self { cells, faces })
    }

    fn encode(self, t: &Trial, witness: &mut Encoder) -> Result<()> {
        let h = &t.h;
        if self.cells.len() != h.schedule.bins.len() {
            return Err("missing writer cell".into());
        }
        let mut rows = Vec::with_capacity(self.cells.len());
        for (i, (key, row)) in self.cells.into_iter().enumerate() {
            if i != key {
                return Err("misrouted writer cell".into());
            }
            check(h, i, &row)?;
            rows.push(row);
        }
        let routed = t.map.as_ref().is_some_and(|map| map.incident.is_some());
        if self.faces.len() != if routed { h.schedule.faces.len() } else { 0 } {
            return Err("writer face coverage".into());
        }
        let records = if routed {
            let mut fluxes = Vec::with_capacity(self.faces.len());
            let mut measures = Vec::with_capacity(self.faces.len());
            for (j, (key, row)) in self.faces.into_iter().enumerate() {
                if j != key {
                    return Err("misrouted writer face".into());
                }
                let (sample, measure) = history::decode(h, &t.metric, j, &row)?;
                fluxes.push(sample);
                measures.push(measure);
            }
            Some((fluxes, measures))
        } else {
            None
        };
        encode_witness(h, &t.metric, &rows, records, witness);
        Ok(())
    }
}

impl<L: Layout, const LOCAL: bool> DistributedMovingSteps3<'_, L, LOCAL> {
    /// Collectively return the same native image as `checkpoint_bytes` on
    /// just one writer. Other ranks receive None. Use a sparse layout to
    /// avoid sending the cell and face histories to non-writers.
    pub fn checkpoint_on_rank(&self, metadata: &[u8], writer: usize) -> Result<Option<Vec<u8>>> {
        let mut setup = Encoder::new();
        setup.usize(writer);
        setup.boolean(self.run.active.is_some());
        setup.boolean(self.placement.routed);
        if let Some(t) = &self.run.active {
            setup.u64(u64::from(t.h.tick));
        }
        self.layout
            .agree(&mhd_io::digest(&[&setup.finish(), metadata]))?;
        if writer >= self.layout.ranks().get() {
            return Err("invalid moving checkpoint writer".into());
        }
        let parent = match &self.run.parent {
            Parent::Local(snapshot) => snapshot.on_writer(self.layout, writer, metadata)?,
            Parent::Resident(_) | Parent::Restage(..) => None,
        };
        let output = match &self.run.active {
            Some(t) => Output::gather(self.layout, t, writer)?,
            None => Output::default(),
        };
        // Finish all data collectives before validating the writer's rows.
        // Another rank must never continue if the writer rejected the image.
        let result = if self.layout.rank() == writer {
            let bytes = match (&self.run.parent, parent) {
                (p @ (Parent::Resident(_) | Parent::Restage(..)), None) => p.image(metadata, None),
                (Parent::Local(_), Some(b)) => Ok(b),
                _ => Err("invalid moving writer parent".into()),
            };
            bytes
                .and_then(|image| {
                    self.run
                        .encode_checkpoint(&image, |t, w| output.encode(t, w))
                })
                .map(Some)
        } else if output.cells.is_empty() && output.faces.is_empty() {
            Ok(None)
        } else {
            Err("non-writer received checkpoint rows".into())
        };
        self.layout.agree(&[u8::from(result.is_ok())])?;
        result
    }
}
