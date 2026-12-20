//! Resolve the sparse motion dependencies before differentiating the curl.
//! Only the static coefficients are needed to discover the subscriptions.
use super::*;

/// One digest per nonempty directed pair covers both the raw transpose
/// coefficients and the velocity-dependent cell derivatives. Every receiver
/// hashes the values in its actual motion table, including their ordinals.
struct ClosingProof {
    sent: Vec<Vec<u8>>,
    receive_ids: Vec<Vec<usize>>,
}

impl ClosingProof {
    fn signatures(
        part: &RoutedGeometry,
        rows: &[Vec<usize>],
        columns: &[Option<[u8; 32]>],
        support: &SupportedGeometry3,
        route: &stage::routing::Route<'_>,
        time: f64,
        outgoing: bool,
    ) -> Result<Vec<Vec<u8>>> {
        let rank = route.transport.local_rank();
        let size = route.transport.rank_count().get();
        if rows.len() != size || columns.len() != size {
            return Err("unmatched closing curl peers".into());
        }
        let motion = part.rates.cells_and_faces();
        rows.iter()
            .zip(columns)
            .enumerate()
            .map(|(r, (ids, column))| {
                if r == rank || (ids.is_empty() && column.is_none()) {
                    return Ok(Vec::new());
                }
                let (source, dest) = if outgoing { (rank, r) } else { (r, rank) };
                let mut w = mhd_io::Encoder::new();
                w.usize(source);
                w.usize(dest);
                w.u64(route.tick.into());
                w.float(time);
                w.bytes(&motion.trajectory_digest());
                w.bytes(column.as_ref().map_or(&[][..], |v| v.as_slice()));
                for &i in ids {
                    if route.cells.get(i) != Some(&source) {
                        return Err("wrong closing motion producer".into());
                    }
                    let row = motion.cell(support.geometry().cell_ref(i)?)?;
                    w.usize(i);
                    w.float(row.volume_rate);
                    w.floats(&row.centroid_velocity);
                }
                Ok(mhd_io::digest(&[b"lloyd-close-curl-v1", &w.finish()]).to_vec())
            })
            .collect()
    }

    fn prepare(
        part: &RoutedGeometry,
        plan: &parallel::halo::PeerPlan<'_>,
        columns: &projection::ColumnExchange,
        support: &SupportedGeometry3,
        route: &stage::routing::Route<'_>,
        time: f64,
    ) -> Result<Self> {
        let layout = route.transport;
        let size = layout.rank_count().get();
        if !plan.valid(layout.local_rank(), size) {
            return Err("invalid closing motion plan".into());
        }
        let sent = Self::signatures(part, &plan.send, &columns.sent, support, route, time, true)?;
        let mut receive_ids = vec![Vec::new(); size];
        for &i in &plan.wanted {
            receive_ids[plan.owners[i]].push(i);
        }
        Ok(Self { sent, receive_ids })
    }

    fn verify(
        self,
        part: &RoutedGeometry,
        columns: &projection::ColumnExchange,
        support: &SupportedGeometry3,
        route: &stage::routing::Route<'_>,
        time: f64,
    ) -> Result<[usize; 2]> {
        let layout = route.transport;
        let packets = layout.direct_messages(&self.sent)?;
        let expected = Self::signatures(
            part,
            &self.receive_ids,
            &columns.received,
            support,
            route,
            time,
            false,
        );
        let valid = expected.is_ok_and(|values| values == packets);
        layout.agree_bytes(&[u8::from(valid)])?;
        if !valid {
            return Err("closing curl coefficient or motion sample mismatch".into());
        }
        let count = |blocks: &[Vec<u8>]| blocks.iter().filter(|b| !b.is_empty()).count();
        Ok([count(&self.sent), count(&packets)])
    }
}

/// Assign flux work before allocating the operator rows. The fit needs
/// second neighbours, but only owner donors and assigned faces require
/// direct access to an incidence list during transport.
fn sparse_field(
    support: &Arc<SupportedGeometry3>,
    samples: ClosingSamples,
    ids: &[usize],
    parent: &Arc<StencilKeys3>,
    previous: Option<&Arc<SharedFaceCurl3>>,
    assigned: &[usize],
) -> Result<(Arc<SharedFaceCurl3>, Vec<usize>)> {
    let g = support.geometry();
    let incident = support
        .support_ordinals()
        .ok_or("missing incident geometry for sparse setup")?;
    let mut keep = vec![false; g.cells().len()];
    for &i in ids {
        *keep.get_mut(i).ok_or("invalid sparse owner")? = true;
    }
    let mut endpoints = vec![false; keep.len()];
    // The drift and reopening have the same closed incident inventory.
    // Other rows are required only for this rank's own Riemann solves.
    for &j in incident {
        let f = g.local_face(j)?;
        keep[f.left as usize] = true;
        keep[f.right.ok_or("incomplete periodic sparse face")? as usize] = true;
    }
    for &j in assigned {
        let f = g.local_face(j)?;
        let l = f.left as usize;
        let r = f.right.ok_or("incomplete periodic sparse face")? as usize;
        endpoints[l] = true;
        endpoints[r] = true;
        keep[l] = true;
        keep[r] = true;
    }
    let traces: Vec<_> = endpoints
        .into_iter()
        .enumerate()
        .filter_map(|(i, t)| t.then_some(i))
        .collect();
    // A velocity change does not affect a static fit. Require the exact
    // immutable support and stencil graph, the same targets, and all and
    // only the rows selected by the current producer and donor cuts.
    if let Some(field) = previous {
        if samples != ClosingSamples::OwnerSlopes
            || !field.owner_slopes()
            || !field.mesh().shares_support(support)
            || !Arc::ptr_eq(&field.closing_keys(ids)?, parent)
            || keep
                .iter()
                .enumerate()
                .any(|(i, &needed)| field.local_fit(i).is_some() != needed)
        {
            return Err("changed synchronized magnetic cut".into());
        }
        return Ok((Arc::clone(field), traces));
    }
    let mesh = match samples.face_view() {
        Some(false) if samples == ClosingSamples::OwnerSlopes => {
            operator_mesh::OperatorMesh3::from_supported_rings(support, &keep, |i, ring| {
                parent.read_ring(g, i, ring)
            })?
        }
        Some(audit) => operator_mesh::OperatorMesh3::from_supported_for(support, &keep, audit)?,
        None => operator_mesh::OperatorMesh3::from_validated_for(g, &keep)?,
    };
    let field = SharedFaceCurl3::for_limiter(
        mesh,
        g,
        parent,
        ids,
        &traces,
        Some(incident),
        true,
        samples == ClosingSamples::OwnerSlopes,
    )?;
    Ok((Arc::new(field), traces))
}

impl RoutedGeometry {
    fn build(
        support: &Arc<SupportedGeometry3>,
        velocity: &BTreeMap<CellId, Vec3>,
        correction: InductionCorrection3,
        owners: MetricOwners<'_>,
        assembly: Assembly<'_>,
        samples: ClosingSamples,
    ) -> Result<Self> {
        use std::borrow::Cow;
        let cut = owners.assembly.ok_or("missing motion producers")?;
        let parent = owners.parent.ok_or("missing motion stencils")?;
        let g = support.geometry();
        let (saved, previous, jobs) = match assembly {
            Assembly::Drift(_, jobs) => (
                None,
                None,
                jobs.map(|j| j.take(g, cut).map(Cow::Owned)).transpose()?,
            ),
            Assembly::Reopen(_, screen, field, routes) => {
                let jobs = routes
                    .map(|r| r.jobs(support, cut, owners.ids).map(Cow::Borrowed))
                    .transpose()?;
                (screen, field, jobs)
            }
        };
        let (field, traces, assigned) = if samples.sparse() {
            if !owners.owner_columns || !owners.local_linear {
                return Err("sparse setup requires owner columns and linear fits".into());
            }
            let assigned = match jobs {
                Some(local) => local,
                None => Cow::Owned(
                    stage::distributed::moment_assignments(g, cut.size, cut.curve)?
                        .enumerate()
                        .filter_map(|(j, r)| (r == cut.rank).then_some(j))
                        .collect(),
                ),
            };
            let (field, traces) =
                sparse_field(support, samples, owners.ids, parent, previous, &assigned)?;
            (field, traces, assigned)
        } else {
            let (field, traces, assigned) =
                restricted_field(support, owners.ids, cut, parent, owners.owner_columns)?;
            (Arc::new(field), traces, Cow::Owned(assigned))
        };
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
        support: &Arc<SupportedGeometry3>,
        velocity: &BTreeMap<CellId, Vec3>,
        correction: InductionCorrection3,
        owners: MetricOwners<'_>,
        route: &stage::routing::Route<'_>,
        assembly: Assembly<'_>,
    ) -> Result<Self> {
        let layout = route.transport;
        let (time, saved, previous, reopening) = match &assembly {
            Assembly::Drift(time, jobs) => {
                if let Some(p) = &mut work.profile {
                    p.reused_flux_jobs = jobs.as_ref().map(|j| j.indices.len());
                }
                (*time, None, None, false)
            }
            Assembly::Reopen(time, screen, field, _) => (*time, *screen, *field, true),
        };
        let samples = work.closing_samples;
        let sparse = samples.sparse();
        let built =
            work.compute(|| Self::build(support, velocity, correction, owners, assembly, samples));
        // A failed fit or polygon must abort all ranks before communication.
        layout.agree_bytes(&[
            u8::from(built.is_ok()),
            u8::from(saved.is_some()),
            u8::from(previous.is_some()),
            u8::from(work.compact_columns),
        ])?;
        let mut part = built?;
        let columns = if saved.is_some() {
            projection::ColumnExchange::default()
        } else {
            part.screen.exchange_columns(
                &part.field,
                route,
                time,
                part.rates.cells_and_faces().trajectory_digest(),
                work.compact_columns,
            )?
        };
        let stats = columns.stats;
        let plan = part
            .screen
            .motion_plan(route.cells, layout.rank_count().get());
        // Measure the actual operator after quadratic fitting and transpose
        // assembly, before the older transport-only path discards its rows.
        if let Some(p) = &mut work.profile {
            let mesh = part.field.mesh();
            let [rows, entries, capacity, width, restored] = mesh.incidence_storage();
            let [samples, images, direct] = owners
                .parent
                .ok_or("missing fit key inventory")?
                .key_storage();
            let inventory = [
                rows,
                entries,
                capacity,
                width,
                restored,
                mesh.degree_storage(),
                samples,
                images,
                direct,
            ];
            if reopening {
                p.reopen_setup = Some(inventory);
            } else {
                p.fit_setup = Some(inventory);
            }
        }
        let compact = work.closing_samples == ClosingSamples::TransportAdjacency;
        let retained = if compact {
            Arc::get_mut(&mut part.field)
                .ok_or(moving_mesh::three_d::fit::FitError3::InvalidSample)
                .and_then(|field| field.retain_transport_incidences(&part.traces))
        } else {
            Ok(())
        };
        layout.agree_bytes(&[
            u8::from(plan.is_ok()),
            u8::from(compact) + 2 * u8::from(sparse),
            u8::from(retained.is_ok()),
        ])?;
        retained?;
        let plan = plan?;
        let proof = if owners.synchronized {
            let check = ClosingProof::prepare(&part, &plan, &columns, support, route, time);
            layout.agree_bytes(&[u8::from(check.is_ok())])?;
            Some(check?)
        } else {
            None
        };
        let [sent, received] = work
            .sweeps
            .ok_or("missing motion transport")?
            .motion_cells(&mut part.rates, plan)?;
        if let Some(proof) = proof {
            let [outgoing, incoming] = proof.verify(&part, &columns, support, route, time)?;
            if let Some(p) = &mut work.profile {
                let mut all = 0;
                let mut held = 0;
                for i in 0..route.cells.len() {
                    all += part.field.sample_count(i);
                    if let Some(fit) = part.field.local_fit(i) {
                        held += fit.owners.len();
                    }
                }
                p.close_curl = Some([all, held, outgoing, incoming]);
            }
        }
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
            p.motion_index_bytes = Some(part.rates.cells_and_faces().ordinal_bytes());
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
