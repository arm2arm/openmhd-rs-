//! Resolve the sparse motion dependencies before differentiating the curl.
//! Only the static coefficients are needed to discover the subscriptions.
use super::*;

impl RoutedGeometry {
    fn build(
        support: &SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        correction: InductionCorrection3,
        owners: MetricOwners<'_>,
        saved: Option<&projection::Retained>,
    ) -> Result<Self> {
        let cut = owners.assembly.ok_or("missing motion producers")?;
        let parent = owners.parent.ok_or("missing motion stencils")?;
        let (field, traces, assigned) =
            restricted_field(support, owners.ids, cut, parent, owners.owner_columns)?;
        let screen = match saved {
            Some(matrix) => matrix.open(support, owners.ids, correction)?,
            None => ScreenedCurl::assemble(&field, correction, Some(owners.ids))?,
        };
        let rates = PrescribedPolygonRates3::build_owned(support, velocity, owners.ids, &assigned)?;
        Ok(Self {
            field,
            traces,
            screen,
            rates,
        })
    }

    pub(in super::super) fn prepare(
        work: &mut Work<'_>,
        support: &SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        correction: InductionCorrection3,
        owners: MetricOwners<'_>,
        route: &stage::routing::Route<'_>,
        assembly: Assembly<'_>,
    ) -> Result<Self> {
        let layout = route.transport;
        let (time, saved, reopening) = match assembly {
            Assembly::Drift(time) => (time, None, false),
            Assembly::Reopen(time, screen) => (time, screen, true),
        };
        let built = work.compute(|| Self::build(support, velocity, correction, owners, saved));
        // A failed fit or polygon must abort all ranks before communication.
        layout.agree_bytes(&[
            u8::from(built.is_ok()),
            u8::from(saved.is_some()),
            u8::from(work.compact_columns),
        ])?;
        let mut part = built?;
        let stats = if saved.is_some() {
            [0; 3]
        } else {
            part.screen.exchange_columns(
                &part.field,
                route,
                time,
                part.rates.cells_and_faces().trajectory_digest(),
                work.compact_columns,
            )?
        };
        let plan = part
            .screen
            .motion_plan(route.cells, layout.rank_count().get());
        layout.agree_bytes(&[u8::from(plan.is_ok())])?;
        let [sent, received] = work
            .sweeps
            .ok_or("missing motion transport")?
            .motion_cells(&mut part.rates, plan?)?;
        if let Some(p) = &mut work.profile {
            if reopening {
                let [rows, cols, remote, peers] = part
                    .screen
                    .opening_inventory(route.cells, layout.local_rank());
                p.opening_matrix = Some([
                    usize::from(saved.is_some()),
                    rows,
                    cols,
                    remote,
                    peers,
                    stats[0],
                    stats[1],
                    stats[2],
                ]);
            } else {
                p.column_exchange = stats;
            }
            p.motion_rows = Some([
                owners.ids.len(),
                sent,
                received,
                part.rates.cells_and_faces().stored_rows()[1],
            ]);
        }
        Ok(part)
    }
}
