//! Magnetic samples for a mixed Lloyd close and its next opening.
//! A smooth donor sees its neighbours' slopes. Phi enters only the
//! receiving cell's own quadratic fit. Retain complete gas shadows.
use super::*;
use parallel::halo::HaloRows;
use stage::stencil::Inputs;

pub(super) struct Requests {
    a: CellPlan,
    phi: CellPlan,
}

fn unpack<const N: usize>(
    plan: &CellPlan,
    rank: usize,
    rows: HaloRows<N>,
) -> Result<(Vec<usize>, Vec<[f64; N]>)> {
    let n = match plan {
        CellPlan::Global(p) => p.owners().len(),
        CellPlan::Local(p) => p.count(),
    };
    if !plan.covers(rank, &rows) || !rows.values().flatten().all(|v| v.is_finite()) {
        return Err("invalid synchronized magnetic sample coverage".into());
    }
    let mut slots = vec![usize::MAX; n];
    for (k, &i) in rows.keys().enumerate() {
        slots[i] = k;
    }
    Ok((slots, rows.into_values().collect()))
}

impl Requests {
    fn build(op: &SharedFaceCurl3, gas: &HaloPlan, rank: usize) -> Result<(Self, Inputs)> {
        let cells: Vec<_> = gas.owners().iter().map(|&r| vec![r]).collect();
        let donors = potential::expand(op, &cells)?;
        let slopes = if op.owner_slopes() {
            donors.clone()
        } else {
            potential::expand(op, &donors)?
        };
        let selected = |sets: &[Vec<usize>]| {
            sets.iter()
                .enumerate()
                .filter_map(|(i, ranks)| ranks.binary_search(&rank).is_ok().then_some(i))
                .collect::<Vec<_>>()
        };
        let cut = Inputs {
            owned: selected(&cells),
            donors: selected(&donors),
            slopes: selected(&slopes),
            scalar_slots: Vec::new(),
        };
        let requests = Self {
            a: CellPlan::Global(potential::samples(op, gas, &slopes)?),
            phi: CellPlan::Global(potential::samples(op, gas, &cells)?),
        };
        Ok((requests, cut))
    }

    fn peers(
        op: &SharedFaceCurl3,
        owners: &[usize],
        gas: &parallel::halo::RowRoutes,
    ) -> Result<(Self, Inputs)> {
        let mut graph = potential::PeerGraph::new(op, owners, gas)?;
        let bit = 1u64 << (gas.rank() % 64);
        let mut cut = Inputs {
            owned: gas.local().to_vec(),
            donors: Vec::new(),
            slopes: Vec::new(),
            scalar_slots: Vec::new(),
        };
        let a = graph.vector(|round, masks| {
            let selected = masks
                .iter()
                .enumerate()
                .filter_map(|(i, &mask)| (mask & bit != 0).then_some(i));
            if round == 1 {
                cut.donors.extend(selected);
            } else {
                cut.slopes.extend(selected);
            }
        })?;
        if op.owner_slopes() {
            cut.slopes.clone_from(&cut.donors);
        }
        let phi = graph.scalar()?;
        Ok((
            Self {
                a: CellPlan::Local(a),
                phi: CellPlan::Local(phi),
            },
            cut,
        ))
    }

    /// The sender binds the original owner values. The receiver binds
    /// what was actually delivered. Include channel and ordinal before
    /// the existing source, destination, clock and time acknowledgement.
    pub(super) fn bind(
        &self,
        map: &CellMap,
        cells: &[CellState3],
        stencil: &Stencil,
        proof: &mut field::Proof,
    ) {
        let vector = |w: &mut Encoder, i: usize, a: &Vec3| {
            w.u64(3);
            w.usize(i);
            w.floats(a);
        };
        let scalar = |w: &mut Encoder, i: usize, p: f64| {
            w.u64(1);
            w.usize(i);
            w.float(p);
        };
        // Every scalar recipient also needs the vector. Preserve the
        // (ordinal, vector, optional scalar) order in each peer's receipt.
        self.a.outgoing(&map.global, |i, r| {
            let c = &cells[map.slot.get(i).expect("checked magnetic producer")];
            vector(&mut proof.send[r], i, &c.potential);
            if self.phi.sends(i, r) {
                scalar(&mut proof.send[r], i, c.phi);
            }
        });
        for (i, &r) in map.owner.iter().enumerate() {
            if let Some(a) = stencil.a.get(stencil.potential_slot(i)) {
                vector(&mut proof.recv[r], i, a);
            }
            if let Some(p) = stencil.phi.get(stencil.scalar_slot(i)) {
                scalar(&mut proof.recv[r], i, p[0]);
            }
        }
    }
}

impl CellMap {
    pub(super) fn receive_inputs(
        &self,
        layout: &dyn Transport,
        op: &SharedFaceCurl3,
        gas: &CellPlan,
        cells: &[CellState3],
        stencil: &mut Stencil,
    ) -> Result<Requests> {
        let rank = layout.local_rank();
        let (plans, mut cut) = agreed(
            layout,
            (|| -> Result<_> {
                gas.check(self, rank, layout.rank_count().get())?;
                let (plans, cut) = match gas {
                    CellPlan::Global(p) => Requests::build(op, p, rank)?,
                    CellPlan::Local(p) => Requests::peers(op, &self.owner, p)?,
                };
                if cut.owned != self.global
                    || cells.len() != cut.owned.len()
                    || op.targets().is_some_and(|ids| ids != cut.owned)
                {
                    return Err("wrong synchronized input cut".into());
                }
                if op.targets().is_some()
                    && (0..self.owner.len()).any(|i| {
                        op.donor(i) != cut.donors.binary_search(&i).is_ok()
                            || op.needs_slope(i) != cut.slopes.binary_search(&i).is_ok()
                    })
                {
                    return Err("inconsistent reopening limiter cut".into());
                }
                Ok((plans, cut))
            })(),
        )?;
        let vectors = layout.closed_vector("moving-closed-a", &plans.a, &|i| {
            Ok(cells[self.slot.get(i).ok_or("non-owner vector potential")?].potential)
        })?;
        let (slots, a) = agreed(layout, unpack(&plans.a, rank, vectors))?;
        let scalars = layout.closed_scalar(&plans.phi, &|i| {
            Ok([cells[self.slot.get(i).ok_or("non-owner cleaning scalar")?].phi])
        })?;
        let (scalar_slots, phi) = agreed(layout, unpack(&plans.phi, rank, scalars))?;
        agreed(
            layout,
            (|| -> Result<()> {
                for &i in &stencil.gas {
                    if slots[i] >= a.len() || scalar_slots[i] >= phi.len() {
                        return Err("incomplete magnetic gas shadow".into());
                    }
                }
                for &i in &cut.slopes {
                    if slots[i] >= a.len() || op.fit(i)?.owners.iter().any(|&j| slots[j] >= a.len())
                    {
                        return Err("missing vector potential fit sample".into());
                    }
                }
                for &i in &cut.owned {
                    if scalar_slots[i] >= phi.len()
                        || op
                            .fit(i)?
                            .owners
                            .iter()
                            .any(|&j| scalar_slots[j] >= phi.len())
                    {
                        return Err("missing cleaning fit sample".into());
                    }
                }
                Ok(())
            })(),
        )?;
        cut.scalar_slots = scalar_slots;
        stencil.potential_slots = Some(slots);
        stencil.inputs = Some(cut);
        stencil.a = a;
        stencil.phi = phi;
        Ok(plans)
    }
}

/// Dense closing arrays need an explicit filter. Both compact routes
/// already hold exactly the next receiver's samples in ordinal order.
pub(super) fn opening_digest(
    stencil: &Stencil,
    state: &[CellState3],
    field: Option<&[Vec3]>,
    filter: Option<(&CellPlan, usize, &[usize])>,
) -> [u8; 32] {
    let mut w = Encoder::new();
    if stencil.inputs.is_some() {
        w.bytes(b"split-opening-inputs-v1");
    }
    for i in 0..stencil.cell_count() {
        if filter.is_some_and(|(plan, rank, owners)| !plan.receives(rank, owners[i], i)) {
            continue;
        }
        let Some(a) = stencil.a.get(stencil.potential_slot(i)) else {
            continue;
        };
        w.usize(i);
        w.floats(a);
        let scalar = stencil.phi.get(stencil.scalar_slot(i));
        if stencil.inputs.is_some() {
            w.u64(u64::from(scalar.is_some()));
        }
        if let Some(phi) = scalar {
            w.float(phi[0]);
        }
        let k = stencil.slot(i);
        if k != usize::MAX {
            w.floats(&state[k].conserved);
            if let Some(b) = field {
                w.floats(&b[k]);
            }
        }
    }
    mhd_io::digest(&[&w.finish()])
}

#[cfg(test)]
pub(super) fn check_peer(
    op: &SharedFaceCurl3,
    gas: &HaloPlan,
    local: &parallel::halo::RowRoutes,
) -> Result<()> {
    let rank = local.rank();
    let (a, full) = Requests::build(op, gas, rank)?;
    let (b, peer) = Requests::peers(op, gas.owners(), local)?;
    assert_eq!(peer.owned, full.owned);
    assert_eq!(peer.donors, full.donors);
    assert_eq!(peer.slopes, full.slopes);
    for (before, after) in [(&a.a, &b.a), (&a.phi, &b.phi)] {
        for (i, &src) in gas.owners().iter().enumerate() {
            assert_eq!(before.receives(rank, src, i), after.receives(rank, src, i));
        }
        let collect = |p: &CellPlan| {
            let mut messages = vec![Vec::new(); local.send().len()];
            p.outgoing(local.local(), |i, dst| messages[dst].push(i));
            messages
        };
        assert_eq!(collect(before), collect(after));
    }
    for &i in local.local() {
        for dst in 0..local.send().len() {
            assert!(!b.phi.sends(i, dst) || b.a.sends(i, dst));
        }
    }
    Ok(())
}

#[cfg(test)]
pub(super) fn check_corner(op: &SharedFaceCurl3, gas: &HaloPlan, wide: &[usize]) -> Result<()> {
    let (plan, cut) = Requests::build(op, gas, 0)?;
    let ids = |p: &CellPlan, r| {
        (0..gas.owners().len())
            .filter(|&i| p.receives(r, gas.owners()[i], i))
            .collect::<Vec<_>>()
    };
    assert_eq!(ids(&plan.a, 0), wide);
    let scalar = ids(&plan.phi, 0);
    assert_eq!(cut.owned, [0]);
    assert!(cut.slopes.len() > cut.donors.len() && cut.donors.len() > 1);
    assert!(scalar.len() < wide.len());
    assert!(scalar.contains(&9) && scalar.contains(&0));
    assert!(op.routing_owners(0).all(|i| scalar.contains(&i)));
    for p in [&plan.a, &plan.phi] {
        assert_eq!(ids(p, 2), [27]);
        assert!(ids(p, 3).is_empty());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn split_input_coverage_checks_idle_ranks_and_nonfinite_samples() -> Result<()> {
        let plan = HaloPlan::new(
            vec![1, 0, 1, 2],
            [(0, 1), (1, 0), (2, 1), (3, 2), (2, 0), (2, 0)],
        )?;
        let local = |rank| {
            parallel::halo::RowRoutes::cell_masks(rank, 4, plan.owners(), |_, masks| {
                masks.copy_from_slice(&[2, 1, 3, 4]);
                Ok(())
            })
        };
        let peers = (CellPlan::Local(local(0)?), CellPlan::Local(local(3)?));
        let dense = CellPlan::Global(plan);
        for (plan, idle) in [(&dense, &dense), (&peers.0, &peers.1)] {
            let signed = [-0.0];
            let good = HaloRows::from([(1, signed), (2, [0.25])]);
            let (slots, rows) = unpack(plan, 0, good.clone())?;
            assert_eq!(slots, [usize::MAX, 0, 1, usize::MAX]);
            assert_eq!(rows[0][0].to_bits(), (-0_f64).to_bits());
            assert_eq!(rows[1], [0.25]);
            assert!(unpack(plan, 0, HaloRows::from([(1, signed)])).is_err());
            assert!(unpack(plan, 0, HaloRows::from([(0, signed), (2, [0.25])])).is_err());
            assert!(unpack(plan, 0, HaloRows::from([(1, signed), (2, [f64::NAN])])).is_err());
            assert!(unpack(idle, 3, good).is_err());
            assert!(unpack(idle, 3, HaloRows::<3>::new())?.1.is_empty());
        }
        Ok(())
    }
}
