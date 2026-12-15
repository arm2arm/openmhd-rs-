//! Resolve the sparse motion dependencies before differentiating the curl.
//! Only the static coefficients are needed to discover the subscriptions.
use super::*;

impl RoutedGeometry {
    fn build(
        support: &SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        correction: InductionCorrection3,
        owners: MetricOwners<'_>,
    ) -> Result<Self> {
        let cut = owners.assembly.ok_or("missing motion producers")?;
        let parent = owners.parent.ok_or("missing motion stencils")?;
        let (field, traces, assigned) =
            restricted_field(support, owners.ids, cut, parent, owners.owner_columns)?;
        let screen = ScreenedCurl::assemble(&field, correction, Some(owners.ids))?;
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
        time: f64,
    ) -> Result<Self> {
        let layout = route.transport;
        let built = work.compute(|| Self::build(support, velocity, correction, owners));
        // A failed fit or polygon must abort all ranks before communication.
        layout.agree_bytes(&[u8::from(built.is_ok())])?;
        let mut part = built?;
        let stats = part.screen.exchange_columns(
            &part.field,
            route,
            time,
            part.rates.cells_and_faces().trajectory_digest(),
        )?;
        let plan = part
            .screen
            .motion_plan(route.cells, layout.rank_count().get());
        layout.agree_bytes(&[u8::from(plan.is_ok())])?;
        let [sent, received] = work
            .sweeps
            .ok_or("missing motion transport")?
            .motion_cells(&mut part.rates, plan?)?;
        if let Some(p) = &mut work.profile {
            p.column_exchange = stats;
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
