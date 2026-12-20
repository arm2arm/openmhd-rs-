//! Closing gas predictors. A cell is delivered to its Riemann stencil
//! and one interval of the ordered conservation and velocity deposit.
//! Those subscriptions overlap. Use exactly one transfer per consumer.
use super::*;
use mhd_io::digest;
use parallel::halo::HaloRows;

const ECHO: u64 = 0x4d33_4743_0000_0001;

fn acknowledgement(src: usize, dst: usize, tick: u32, time: f64, data: Encoder) -> Vec<u8> {
    let rows = data.finish();
    if rows.is_empty() {
        return Vec::new();
    }
    let mut w = Encoder::new();
    w.usize(src);
    w.usize(dst);
    w.u64(u64::from(tick));
    w.float(time);
    w.bytes(&digest(&[&rows]));
    seal(ECHO, &w.finish())
}

fn encode_row(w: &mut Encoder, i: usize, u: &Conservative) {
    w.usize(i);
    w.floats(u);
}

impl CellMap {
    /// Compare the actual delivered values with their producers, including
    /// signed zero. An in-range but stale halo must fail before the fold.
    #[allow(clippy::too_many_arguments)]
    fn closing_rows(
        &self,
        layout: &dyn Transport,
        plan: &CellPlan,
        h: &Hierarchy,
        cells: &[CellState3],
        stencil: &Stencil,
        tick: u32,
        time: f64,
        proof_rows: field::Proof,
    ) -> Result<(HaloRows<7>, [u8; 32])> {
        let field::Proof { mut send, mut recv } = proof_rows;
        let rank = layout.local_rank();
        let size = layout.rank_count().get();
        let checked = (|| -> Result<_> {
            plan.check(self, rank, size)?;
            if self.global.len() != cells.len()
                || tick != h.clock.ticks()
                || !self.global.iter().copied().eq(self
                    .owner
                    .iter()
                    .enumerate()
                    .filter_map(|(i, &r)| (r == rank).then_some(i)))
            {
                return Err("wrong synchronized gas cut".into());
            }
            let mut proof = Encoder::new();
            proof.bytes(&self.ids);
            proof.usize(rank);
            proof.u64(u64::from(tick));
            proof.float(time);
            for (s, (&i, c)) in self.global.iter().zip(cells).enumerate() {
                let u: Conservative =
                    std::array::from_fn(|k| h.cells[s].conserved[k] + h.pending[s][k]);
                if self.slot.get(i) != Some(s)
                    || !plan.sends(i, rank)
                    || u != c.conserved
                    || stencil.a[stencil.potential_slot(i)].map(f64::to_bits)
                        != c.potential.map(f64::to_bits)
                    || stencil.phi[stencil.scalar_slot(i)][0].to_bits() != c.phi.to_bits()
                {
                    return Err("unposted or inconsistent synchronized gas row".into());
                }
                encode_row(&mut proof, i, &c.conserved);
                if stencil.inputs.is_some() {
                    proof.floats(&c.potential);
                    proof.float(c.phi);
                }
            }
            plan.outgoing(&self.global, |i, dst| {
                let s = self.slot.get(i).expect("checked gas producer");
                encode_row(&mut send[dst], i, &cells[s].conserved);
            });
            let expected: Vec<Vec<u8>> = send
                .into_iter()
                .enumerate()
                .map(|(r, w)| acknowledgement(rank, r, tick, time, w))
                .collect();
            Ok((expected, digest(&[&proof.finish()])))
        })();
        let (mut expected, hash) = agreed(layout, checked)?;
        let compute = |i: usize| -> std::result::Result<[f64; 7], String> {
            let s = self
                .slot
                .get(i)
                .ok_or("gas close requested from non-owner")?;
            let mut row = [0.; 7];
            row[0] = i as f64;
            row[1] = f64::from(tick);
            row[2..].copy_from_slice(&cells[s].conserved);
            Ok(row)
        };
        let rows = match plan {
            CellPlan::Global(p) => layout.predict_gas(p, &compute)?,
            CellPlan::Local(p) => layout.predict_local_gas(p, &compute)?,
        };
        let verify = (|| -> Result<Vec<Vec<u8>>> {
            if !plan.covers(rank, &rows) {
                return Err("wrong synchronized gas coverage".into());
            }
            for (&i, row) in &rows {
                if row[0] != i as f64
                    || row[1] != f64::from(tick)
                    || row[2] <= 0.
                    || !row.iter().all(|v| v.is_finite())
                {
                    return Err("invalid synchronized gas value, ordinal or clock".into());
                }
                encode_row(&mut recv[self.owner[i]], i, row[2..].try_into()?);
            }
            let mut echo: Vec<_> = recv
                .into_iter()
                .enumerate()
                .map(|(r, w)| acknowledgement(r, rank, tick, time, w))
                .collect();
            if echo[rank] != expected[rank] {
                return Err("changed local synchronized gas".into());
            }
            echo[rank].clear();
            expected[rank].clear();
            Ok(echo)
        })();
        let echo = agreed(layout, verify)?;
        let actual = layout.direct_messages(&echo)?;
        agreed(
            layout,
            if actual == expected {
                Ok(())
            } else {
                Err("changed synchronized gas transfer".into())
            },
        )?;
        let hashes = owner_digests(layout, rank, hash)?;
        Ok((rows, digest(&[hashes.as_flattened()])))
    }

    #[allow(clippy::too_many_arguments)]
    pub(in crate::moving3::local_steps) fn predict_close(
        &self,
        layout: &dyn Transport,
        h: &Hierarchy,
        tick: u32,
        cells: &[CellState3],
        epoch: &Epoch,
        model: &Model3,
        dt: f64,
        time: f64,
        work: &mut Work<'_>,
    ) -> Result<Prediction> {
        let rank = layout.local_rank();
        let size = layout.rank_count().get();
        let (mut stencil, gas_plan, review) =
            self.plan_stencil(layout, epoch, Some((tick as usize - 1) % size))?;
        let review = review.ok_or("missing closing gas review")?;
        let requests = if work.closing_samples != ClosingSamples::Gathered {
            Some(self.receive_inputs(
                layout,
                epoch.magnetic.samples(),
                &gas_plan,
                cells,
                &mut stencil,
            )?)
        } else {
            let Common::Magnetic(a, phi) = common(layout, &self.owner, cells, tick, None)? else {
                return Err("missing closing magnetic prediction".into());
            };
            stencil.a = a;
            stencil.phi = phi;
            None
        };
        let all = agreed(
            layout,
            gas_plan.with_receiver(&self.owner, |i| review.receiver(i)),
        )?;
        let (field, mut proof) = field::prepare(self, layout, epoch, model, &stencil, &all, work)?;
        if let Some(requests) = requests {
            requests.bind(self, cells, &stencil, &mut proof);
        }
        let (rows, key) = self.closing_rows(layout, &all, h, cells, &stencil, tick, time, proof)?;
        if epoch.magnetic.samples().owner_slopes() {
            // The same reviewed gas intervals cover all cells in ID order.
            // Use the physical field already checked by the gas receipts.
            let delivered = agreed(
                layout,
                field
                    .delivered
                    .as_ref()
                    .ok_or_else(|| "missing closing field review".into()),
            )?;
            review.check(layout, epoch, model, (tick, time), delivered, |b| *b)?;
        }
        if let Some(hash) = field.producer_key {
            let hashes = owner_digests(layout, rank, hash)?;
            work.field_key = Some(digest(&[hashes.as_flattened()]));
        }
        stencil.closing_key = Some(key);
        let mut inputs = HaloRows::new();
        let mut gas = Vec::with_capacity(stencil.gas.len());
        let mut shadow = Vec::with_capacity(stencil.gas.len());
        let mut b = Vec::with_capacity(stencil.gas.len());
        let recovered = (|| -> Result<_> {
            let mesh = epoch.magnetic.samples().mesh();
            for (&i, row) in &rows {
                let conserved: Conservative = row[2..].try_into()?;
                let magnetic = field.get(i)?;
                let q = model
                    .eos
                    .recover(conserved.map(|x| x / mesh.cell_at(i).volume), magnetic)?;
                if review.receiver(i) == rank {
                    let mut r = [0.; 12];
                    r[..7].copy_from_slice(row);
                    r[7..10].copy_from_slice(&q.velocity);
                    r[10] = q.density;
                    r[11] = q.pressure;
                    inputs.insert(i, r);
                }
                if stencil.slot(i) != usize::MAX {
                    if stencil.gas.get(gas.len()) != Some(&i) {
                        return Err("wrong closing gas stencil".into());
                    }
                    gas.push(q);
                    b.push(magnetic);
                    shadow.push(CellState3 {
                        conserved,
                        potential: stencil.a[stencil.potential_slot(i)],
                        phi: stencil.phi[stencil.scalar_slot(i)][0],
                    });
                }
            }
            if shadow.len() != stencil.gas.len() {
                return Err("incomplete closing gas stencil".into());
            }
            // The new opening uses the same cut until the next schedule is
            // chosen. Bind each receiver to its exact gas and magnetic rows.
            let dense_plan = stencil
                .inputs
                .is_none()
                .then(|| potential::vector_plan(epoch.magnetic.samples(), &self.owner, &gas_plan))
                .transpose()?;
            Ok(inputs::opening_digest(
                &stencil,
                &shadow,
                work.field_key.map(|_| b.as_slice()),
                dense_plan
                    .as_ref()
                    .map(|p| (p, rank, self.owner.as_slice())),
            ))
        })();
        let recovered = recovered.and_then(|key| -> Result<_> {
            let routes = if work.stencil_open
                && epoch.magnetic.samples().owner_slopes()
                && layout.local_face_routes()
                && epoch.lines.is_none()
            {
                Some(Box::new(stage::stencil::ReopenRoutes::capture(
                    epoch,
                    &stencil,
                    gas_plan,
                    layout.rank_curve(),
                )?))
            } else {
                None
            };
            Ok((key, routes))
        });
        let (key, routes) = agreed(layout, recovered)?;
        work.gas_halo = Some(key);
        work.closing_routes = routes;
        if let Some(p) = &mut work.profile {
            p.magnetic_inputs = stencil.input_counts();
            p.close_gas = Some([
                self.owner.len(),
                cells.len(),
                gas.len(),
                inputs.len(),
                rows.len(),
                0,
            ]);
        }
        drop(rows);
        let fold = Fold {
            epoch,
            origin: h.origin,
            previous: h.bulk,
            dt,
            tick,
        };
        let (posted, bulk, minima, auxiliary) =
            fold.distribute(layout, &review, &inputs, &self.ids, time, work.team)?;
        Ok(Prediction {
            stencil,
            shadow,
            posted,
            closure: Closure {
                b,
                gas,
                auxiliary,
                bulk,
            },
            minima,
            potential_plan: std::time::Duration::ZERO,
            mean_rows: [0; 2],
            close_field: Some(field.saved),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn closing_gas_deduplicates_intersections_and_binds_received_values() -> Result<()> {
        let plan = HaloPlan::new(
            vec![2, 0, 2, 0, 3, 3],
            [(0, 2), (1, 0), (2, 2), (3, 0), (4, 3), (5, 3), (3, 2)],
        )?;
        let review = mean::Review::new(&plan, 4, 0);
        let owners = plan.owners().to_vec();
        let gas = CellPlan::Global(plan);
        let all = gas.with_receiver(&owners, |i| review.receiver(i))?;
        let (CellPlan::Global(plan), CellPlan::Global(union)) = (gas, all) else {
            unreachable!()
        };
        for i in 0..6 {
            for rank in 0..4 {
                assert_eq!(
                    union.wanted(i, rank),
                    plan.wanted(i, rank) || review.receiver(i) == rank
                );
            }
            assert!(union.receivers(i).len() <= plan.receivers(i).len() + 1);
        }
        let ack = |src, dst, tick, time, i, x| {
            let mut w = Encoder::new();
            encode_row(&mut w, i, &[1., 0., x, 0., 1.]);
            acknowledgement(src, dst, tick, time, w)
        };
        let expected = ack(0, 1, 4, 0.5, 2, 0.);
        for bad in [
            ack(1, 0, 4, 0.5, 2, 0.),
            ack(0, 1, 3, 0.5, 2, 0.),
            ack(0, 1, 4, 0.25, 2, 0.),
            ack(0, 1, 4, 0.5, 3, 0.),
            ack(0, 1, 4, 0.5, 2, -0.),
        ] {
            assert_ne!(bad, expected);
        }
        assert!(acknowledgement(0, 1, 4, 0.5, Encoder::new()).is_empty());
        Ok(())
    }
}
