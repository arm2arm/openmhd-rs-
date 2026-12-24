//! Mixed-window gas and magnetic predictors. Only the synchronized parent
//! requires every field on every rank in the potential halo mode.
mod gas;
mod inputs;
mod mean;
mod potential;
mod synchronized;
use super::*;
use crate::auxiliary3::{SmoothVelocity3, VelocitySample3};
use mhd_io::{seal, unseal};
use stage::stencil::Stencil;

const FIELD: u64 = 0x4d33414700000001;
const PARENT: u64 = 0x4d33414700000003;
const MOMENTS: u64 = 0x4d33414700000002;

pub(in super::super::super) struct Prediction {
    pub stencil: Stencil,
    pub shadow: Vec<CellState3>,
    pub posted: Conservative,
    pub closure: Closure,
    pub minima: [f64; 2],
    pub potential_plan: std::time::Duration,
    pub mean_rows: [usize; 2],
    pub close_field: Option<Vec<Vec3>>,
}

fn agreed<T>(layout: &dyn Transport, value: Result<T>) -> Result<T> {
    layout.agree_bytes(&[u8::from(value.is_ok())])?;
    value
}

/// One sealed block per producer. The cell catalogue
/// fixes the order inside each block, even for an empty rank.
fn common(
    layout: &dyn Transport,
    owners: &[usize],
    local: &[CellState3],
    tick: u32,
    synchronized: Option<&Hierarchy>,
) -> Result<Common> {
    let tag = if synchronized.is_some() {
        PARENT
    } else {
        FIELD
    };
    let ranks: Vec<_> = (0..layout.rank_count().get()).collect();
    let packets = layout.exchange(&ranks, &|rank| {
        let mut w = Encoder::new();
        w.usize(rank);
        w.u64(u64::from(tick));
        w.usize(local.len());
        for (s, c) in local.iter().enumerate() {
            if let Some(h) = synchronized {
                let posted: Conservative =
                    std::array::from_fn(|k| h.cells[s].conserved[k] + h.pending[s][k]);
                if posted != c.conserved {
                    return Err("open face at synchronization".into());
                }
                w.floats(&c.conserved);
            }
            w.floats(&c.potential);
            w.float(c.phi);
        }
        Ok(seal(tag, &w.finish()))
    })?;
    let result = (|| -> Result<_> {
        if packets.len() != ranks.len() {
            return Err("missing predictor block".into());
        }
        let mut counts = vec![0usize; ranks.len()];
        for &r in owners {
            counts[r] += 1;
        }
        let mut blocks = Vec::with_capacity(ranks.len());
        for (i, p) in packets.iter().enumerate() {
            let mut r = Decoder::new(unseal(p, tag)?);
            if r.usize()? != i || r.u64()? != u64::from(tick) || r.usize()? != counts[i] {
                return Err("moving field owner or clock".into());
            }
            blocks.push(r);
        }
        let channels = if synchronized.is_some() {
            0
        } else {
            owners.len()
        };
        let mut a = Vec::with_capacity(channels);
        let mut phi = Vec::with_capacity(channels);
        let mut shadow = Vec::with_capacity(owners.len() - channels);
        let mut total = [0.; 5];
        for &rank in owners {
            let conserved = if synchronized.is_some() {
                let u: Conservative = blocks[rank].floats()?;
                if !u.iter().all(|v| v.is_finite()) || u[0] <= 0. {
                    return Err("invalid synchronized gas".into());
                }
                Some(u)
            } else {
                None
            };
            let value: Vec3 = blocks[rank].floats()?;
            let scalar = blocks[rank].float()?;
            if !value.iter().all(|v| v.is_finite()) || !scalar.is_finite() {
                return Err("nonfinite moving field prediction".into());
            }
            if let Some(conserved) = conserved {
                total = add(total, conserved);
                shadow.push(CellState3 {
                    conserved,
                    potential: value,
                    phi: scalar,
                });
            } else {
                a.push(value);
                phi.push([scalar]);
            }
        }
        for r in blocks {
            r.finish()?;
        }
        Ok(if synchronized.is_some() {
            Common::Parent(shadow, total)
        } else {
            Common::Magnetic(a, phi)
        })
    })();
    agreed(layout, result)
}

enum Common {
    Magnetic(Vec<Vec3>, Vec<[f64; 1]>),
    Parent(Vec<CellState3>, Conservative),
}

struct Fold<'a> {
    epoch: &'a Epoch,
    origin: AuxiliaryOrigin3,
    previous: Vec3,
    dt: f64,
    tick: u32,
}

impl Fold<'_> {
    fn shifted(&self, bulk: Vec3) -> Result<AuxiliaryOrigin3> {
        self.origin.shifted(
            self.epoch.support.geometry().domain(),
            add(self.previous, bulk).map(|x| 0.5 * x),
            self.dt,
        )
    }
    fn reduce(&self, rows: &parallel::halo::HaloRows<12>) -> Result<Vec<u8>> {
        let mesh = self.epoch.magnetic.samples().mesh();
        let samples = self.samples(rows, 0..mesh.cell_count())?;
        let mut totals = gas::Totals::default();
        totals.extend(rows, &samples);
        let (total, bulk, minimum) = totals.finish()?;
        let origin = self.shifted(bulk)?;
        let aux = SmoothVelocity3::deposit(mesh.domain().width, origin.position, &samples, 4)?;
        let mut w = Encoder::new();
        w.u64(u64::from(self.tick));
        w.floats(&total);
        w.floats(&bulk);
        w.floats(&minimum);
        w.usize(aux.intervals());
        for value in aux.values() {
            w.floats(&value);
        }
        Ok(seal(MOMENTS, &w.finish()))
    }
    fn decode(&self, packet: &[u8]) -> Result<(Conservative, Vec3, [f64; 2], SmoothVelocity3)> {
        let mut r = Decoder::new(unseal(packet, MOMENTS)?);
        if r.u64()? != u64::from(self.tick) {
            return Err("moving reduction clock mismatch".into());
        }
        let posted: Conservative = r.floats()?;
        let bulk: Vec3 = r.floats()?;
        let minimum: [f64; 2] = r.floats()?;
        let n = r.usize()?;
        if !matches!(n, 1 | 2 | 4)
            || !posted.iter().chain(&bulk).all(|x| x.is_finite())
            || !minimum.iter().all(|&x| x.is_finite() && x > 0.)
        {
            return Err("invalid moving reduction".into());
        }
        let values = (0..n.pow(3))
            .map(|_| r.floats())
            .collect::<std::result::Result<Vec<Vec3>, _>>()?;
        r.finish()?;
        let origin = self.shifted(bulk)?;
        let aux = SmoothVelocity3::from_deposit(
            self.epoch.magnetic.samples().mesh().domain().width,
            origin.position,
            n,
            &values,
        )?;
        Ok((posted, bulk, minimum, aux))
    }
}

struct FieldRequest<'a> {
    stencil: &'a Stencil,
    plan: &'a CellPlan,
    tick: u32,
    root: usize,
    split: Option<(mean::Review, f64)>,
    team: Option<&'a parallel::RankTeam>,
}

impl CellMap {
    pub(in super::super::super) fn publish(
        &self,
        layout: &dyn Transport,
        h: &Hierarchy,
        tick: u32,
        cells: &[CellState3],
    ) -> Result<(Vec<CellState3>, Conservative)> {
        match common(layout, &self.owner, cells, tick, Some(h))? {
            Common::Parent(state, totals) => Ok((state, totals)),
            _ => Err("missing synchronized state".into()),
        }
    }
    /// Evaluate each physical curl row once, in reference face order.
    /// The mean check uses a single rotating rank or contiguous intervals.
    fn local_field(
        &self,
        layout: &dyn Transport,
        epoch: &Epoch,
        model: &Model3,
        request: FieldRequest<'_>,
    ) -> Result<(Vec<Vec3>, [usize; 2])> {
        let FieldRequest {
            stencil,
            plan,
            tick,
            root,
            split,
            team,
        } = request;
        let n = self.owner.len();
        let indices = &self.global;
        let predicted = work::on_team(team, || {
            let identity;
            let slots = match &stencil.potential_slots {
                Some(slots) => slots,
                None => {
                    identity = (0..n).collect::<Vec<_>>();
                    &identity
                }
            };
            epoch
                .magnetic
                .partial_field(&epoch.support, indices, slots, &stencil.a)
        });
        let predicted = agreed(layout, predicted)?;
        let reviewer = |i| {
            split
                .as_ref()
                .map_or(root, |(review, _)| review.receiver(i))
        };
        let compute = |i: usize| -> std::result::Result<[f64; 5], String> {
            let k = self
                .slot
                .get(i)
                .ok_or("magnetic prediction from non-owner")?;
            let [x, y, z] = add(predicted[k], model.mean_field);
            Ok([i as f64, f64::from(tick), x, y, z])
        };
        let delivery = agreed(layout, plan.with_receiver(&self.owner, reviewer))?;
        let rows = match &delivery {
            CellPlan::Global(p) => layout.predict_field(p, &compute)?,
            CellPlan::Local(p) => layout.predict_local_field(p, &compute)?,
        };
        drop(delivery);
        let fields = (|| -> Result<_> {
            let rank = layout.local_rank();
            let review = split.is_none() && rank == root;
            let expected = split
                .as_ref()
                .map_or(if review { n } else { stencil.gas.len() }, |(s, _)| {
                    s.count(rank)
                });
            let mut checked = 0;
            if split.is_none() && rows.len() != expected {
                return Err("wrong magnetic prediction coverage".into());
            }
            let mut field = Vec::with_capacity(stencil.gas.len());
            let mut all = Vec::new();
            for (&i, r) in &rows {
                if i >= n
                    || (stencil.slot(i) == usize::MAX && reviewer(i) != rank)
                    || r[0] != i as f64
                    || r[1] != f64::from(tick)
                    || !r.iter().all(|x| x.is_finite())
                {
                    return Err("invalid moving magnetic predictor".into());
                }
                let b = [r[2], r[3], r[4]];
                if review {
                    all.push(b);
                } else if split
                    .as_ref()
                    .is_some_and(|(review, _)| review.receiver(i) == rank)
                {
                    checked += 1;
                }
                if stencil.slot(i) != usize::MAX {
                    field.push(b);
                }
            }
            if field.len() != stencil.gas.len() {
                return Err("missing moving magnetic predictor".into());
            }
            if review {
                epoch.check_mean(model, &all)?;
            }
            if split.is_some() && checked != expected {
                return Err("missing ordered magnetic field row".into());
            }
            let counts = [checked + all.len(), rows.len() - field.len()];
            Ok((field, counts))
        })();
        let fields = agreed(layout, fields)?;
        if let Some((review, time)) = split {
            review.check(layout, epoch, model, (tick, time), &rows, |r| {
                [r[2], r[3], r[4]]
            })?;
        }
        Ok(fields)
    }

    #[allow(clippy::too_many_arguments)]
    fn gas_halo(
        &self,
        layout: &dyn Transport,
        plan: &CellPlan,
        tick: u32,
        cells: &[CellState3],
        epoch: &Epoch,
        model: &Model3,
        stencil: &Stencil,
        b: &[Vec3],
    ) -> Result<(Vec<CellState3>, Vec<mhd_core::Primitive>)> {
        let mesh = epoch.magnetic.samples().mesh();
        let compute = |i: usize| -> std::result::Result<[f64; 7], String> {
            let s = self.slot.get(i).ok_or("gas row requested from non-owner")?;
            let mut r = [0.; 7];
            r[0] = i as f64;
            r[1] = f64::from(tick);
            r[2..].copy_from_slice(&cells[s].conserved);
            Ok(r)
        };
        let rows = match plan {
            CellPlan::Global(p) => layout.predict_gas(p, &compute)?,
            CellPlan::Local(p) => layout.predict_local_gas(p, &compute)?,
        };
        let recovered = (|| -> Result<_> {
            if rows.len() != stencil.gas.len() {
                return Err("missing gas predictor".into());
            }
            let mut shadow = Vec::with_capacity(rows.len());
            let mut gas = Vec::with_capacity(rows.len());
            for ((key, row), &i) in rows.into_iter().zip(&stencil.gas) {
                if key != i || row[0] != i as f64 || row[1] != f64::from(tick) {
                    return Err("misrouted gas predictor".into());
                }
                let conserved: Conservative = row[2..].try_into().unwrap();
                gas.push(model.eos.recover(
                    conserved.map(|x| x / mesh.cell_at(i).volume),
                    b[shadow.len()],
                )?);
                shadow.push(CellState3 {
                    conserved,
                    potential: stencil.a[stencil.potential_slot(i)],
                    phi: stencil.phi[stencil.scalar_slot(i)][0],
                });
            }
            Ok((shadow, gas))
        })();
        agreed(layout, recovered)
    }

    /// Derive the gas cut once. When a reviewer is needed, observe just
    /// the counts in each word before dropping the remote subscriptions.
    fn plan_stencil(
        &self,
        layout: &dyn Transport,
        epoch: &Epoch,
        root: Option<usize>,
    ) -> Result<(Stencil, CellPlan, Option<mean::Review>)> {
        let size = layout.rank_count().get();
        agreed(
            layout,
            (|| -> Result<_> {
                if layout.local_face_routes() {
                    let mut hits = root.map(|_| mean::Hits::new(self.owner.len(), size));
                    let (s, p) = Stencil::mixed(epoch, &self.owner, layout, |word, bits| {
                        if let Some(h) = &mut hits {
                            h.record(word, bits);
                        }
                    })?;
                    let p = CellPlan::Local(p);
                    p.check(self, layout.local_rank(), size)?;
                    let review = hits.zip(root).map(|(h, r)| h.review(r));
                    Ok((s, p, review))
                } else {
                    let (s, p) = Stencil::build(epoch, &self.owner, layout)?;
                    p.validate(size)?;
                    let review = root.map(|r| mean::Review::new(&p, size, r));
                    let p = CellPlan::Global(p);
                    p.check(self, layout.local_rank(), size)?;
                    Ok((s, p, review))
                }
            })(),
        )
    }

    // Hash only this receiver's ordered subscriptions while the accepted
    // state is still available. A stale but finite ghost must fail too.
    pub(in super::super) fn opening_hash(
        &self,
        layout: &dyn Exchange,
        rank: usize,
        sim: &PeriodicMhd3,
    ) -> Result<[u8; 32]> {
        if sim.state.len() != self.owner.len() {
            return Err("unmatched opening state catalogue".into());
        }
        let (stencil, gas) =
            Stencil::peer_for_rank(&sim.epoch, &self.owner, layout, rank, |_, _| {})?;
        let magnetic = potential::vector_plan(
            sim.epoch.magnetic.samples(),
            &self.owner,
            &CellPlan::Local(gas),
        )?;
        let mut w = Encoder::new();
        for (i, c) in sim.state.iter().enumerate() {
            if magnetic.receives(rank, self.owner[i], i) {
                w.usize(i);
                w.floats(&c.potential);
                w.float(c.phi);
                if stencil.slot(i) != usize::MAX {
                    w.floats(&c.conserved);
                }
            }
        }
        Ok(mhd_io::digest(&[&w.finish()]))
    }

    pub(in super::super) fn opening_halos(
        &self,
        layout: &dyn Transport,
        epoch: &Epoch,
        cells: &[CellState3],
        model: &Model3,
        field: &[Vec3],
        reuse: &opening::Reuse,
    ) -> Result<(Stencil, Vec<CellState3>, Closure)> {
        let fresh;
        let (mut stencil, plan) = if let Some(routes) = &reuse.routes {
            agreed(
                layout,
                (|| -> Result<_> {
                    if !layout.local_face_routes() {
                        return Err("lost direct delivery at Lloyd reopen".into());
                    }
                    let (s, p) = routes.open(epoch)?;
                    p.check(self, layout.local_rank(), layout.rank_count().get())?;
                    Ok((s, p))
                })(),
            )?
        } else {
            let (s, p, _) = self.plan_stencil(layout, epoch, None)?;
            fresh = p;
            (s, &fresh)
        };
        if reuse.owner_inputs {
            self.receive_inputs(layout, epoch.magnetic.samples(), plan, cells, &mut stencil)?;
        } else {
            self.predict_potential(
                layout,
                epoch.magnetic.samples(),
                plan,
                0,
                cells,
                &mut stencil,
            )?;
        }
        let b: Vec<_> = if reuse.owner_field {
            field::reopen(self, layout, plan, field)?
        } else {
            stencil.gas.iter().map(|&i| field[i]).collect()
        };
        let (state, gas) = self.gas_halo(layout, plan, 0, cells, epoch, model, &stencil, &b)?;
        let valid = inputs::opening_digest(&stencil, &state, reuse.owner_field.then_some(&b), None)
            == reuse.halo;
        layout.agree_bytes(&[u8::from(valid)])?;
        if !valid {
            return Err("changed Lloyd opening halo".into());
        }
        Ok((
            stencil,
            state,
            Closure {
                gas,
                b,
                auxiliary: reuse.auxiliary.clone(),
                bulk: reuse.bulk,
            },
        ))
    }

    #[allow(clippy::too_many_arguments)]
    pub(in super::super::super) fn predict_stencil(
        &self,
        layout: &dyn Transport,
        h: &Hierarchy,
        tick: u32,
        cells: &[CellState3],
        epoch: &Epoch,
        model: &Model3,
        dt: f64,
        distributed_field: bool,
        local_potential: bool,
        partitioned_time: Option<f64>,
        partitioned_gas: bool,
        team: Option<&parallel::RankTeam>,
    ) -> Result<Prediction> {
        let stride = h.clock.ticks() >> (h.schedule.finest + 1);
        let root = (tick / stride - 1) as usize % layout.rank_count();
        let (mut stencil, plan, review) =
            self.plan_stencil(layout, epoch, partitioned_time.map(|_| root))?;
        let potential_plan = if local_potential
            && distributed_field
            && epoch.magnetic.samples().targets().is_some()
        {
            self.predict_potential(
                layout,
                epoch.magnetic.samples(),
                &plan,
                tick,
                cells,
                &mut stencil,
            )?
        } else {
            let Common::Magnetic(a, phi) = common(layout, &self.owner, cells, tick, None)? else {
                return Err("missing magnetic prediction".into());
            };
            stencil.a = a;
            stencil.phi = phi;
            std::time::Duration::ZERO
        };
        let (b, mean_rows) = if distributed_field {
            self.local_field(
                layout,
                epoch,
                model,
                FieldRequest {
                    stencil: &stencil,
                    plan: &plan,
                    tick,
                    root,
                    split: review.zip(partitioned_time),
                    team,
                },
            )?
        } else {
            let full = work::on_team(team, || {
                epoch.magnetic_field(model.mean_field, stencil.a.iter().copied())
            })?;
            epoch.check_mean(model, &full)?;
            (stencil.gas.iter().map(|&i| full[i]).collect(), [0; 2])
        };
        let (shadow, gas) =
            self.gas_halo(layout, &plan, tick, cells, epoch, model, &stencil, &b)?;
        // Exactly reproduce the serial order, including for non-contiguous
        // Hilbert cuts. Rotate the accumulator over the common tick grid.
        let review = partitioned_gas
            .then(|| mean::Review::gas(&self.owner, layout.rank_count().get(), root));
        let receiver = |i| review.as_ref().map_or(root, |r| r.receiver(i));
        let compute = |i: usize| -> std::result::Result<[f64; 12], String> {
            let s = self.slot.get(i).ok_or("budget requested from non-owner")?;
            let posted: Conservative =
                std::array::from_fn(|k| h.cells[s].conserved[k] + h.pending[s][k]);
            if tick.is_multiple_of(h.clock.ticks() >> h.schedule.bins[i])
                && posted != cells[s].conserved
            {
                return Err("due moving owner still has an open face".into());
            }
            let q = gas[stencil.slot(i)];
            let mut row = [0.; 12];
            row[0] = i as f64;
            row[1] = f64::from(tick);
            row[2..7].copy_from_slice(&posted);
            row[7..10].copy_from_slice(&q.velocity);
            row[10] = q.density;
            row[11] = q.pressure;
            Ok(row)
        };
        let inputs = if layout.local_face_routes() {
            let routes = agreed(
                layout,
                mean::fold_routes(
                    layout.local_rank(),
                    layout.rank_count().get(),
                    &self.owner,
                    receiver,
                ),
            )?;
            layout.local_fold_input(&routes, &compute)?
        } else {
            let plan = HaloPlan::new(
                self.owner.clone(),
                (0..self.owner.len()).map(|i| (i, receiver(i))),
            )?;
            layout.fold_input(&plan, &compute)?
        };
        let fold = Fold {
            epoch,
            origin: h.origin,
            previous: h.bulk,
            dt,
            tick,
        };
        let (posted, bulk, minima, auxiliary) = if let Some(review) = review {
            let time = partitioned_time.ok_or("partitioned gas needs the ordered mean")?;
            fold.distribute(layout, &review, &inputs, &self.ids, time, team)?
        } else {
            let packet = layout.exchange(&[root], &|_| {
                fold.reduce(&inputs).map_err(|e| e.to_string())
            })?;
            let reduced =
                if packet.len() != 1 || (layout.local_rank() != root && !inputs.is_empty()) {
                    Err("invalid moving reduction recipients".into())
                } else {
                    fold.decode(&packet[0])
                };
            agreed(layout, reduced)?
        };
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
            potential_plan,
            mean_rows,
            close_field: None,
        })
    }
}
