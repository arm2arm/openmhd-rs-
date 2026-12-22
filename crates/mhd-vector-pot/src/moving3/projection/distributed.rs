//! Screened induction in owner order. Keep the actual Krylov vectors
//! local. Reuse exchanges for the row and adjoint actions throughout
//! both solves. Scalar products retain the full reference summation order.
use super::*;
use parallel::halo::{HaloPlan, PeerPlan, RepeatedRows};
use stage::routing::Transport;

/// Each non-self face contributes the union of both fit supports
/// to both incident rows, even when a coefficient cancels exactly.
/// Derive the two subscription lists without the missing matrix entries.
pub(super) fn subscriptions(
    field: &SharedFaceCurl3,
    cells: &[usize],
) -> Result<(HaloPlan, HaloPlan)> {
    let mesh = field.mesh();
    if mesh.cell_count() != cells.len() {
        return Err("unmatched assembly support".into());
    }
    let mut row = vec![Vec::new(); cells.len()];
    let mut column = vec![Vec::new(); cells.len()];
    let mut outputs = Vec::new();
    let mut peers = Vec::new();
    let mut sources = Vec::new();
    for i in 0..cells.len() {
        outputs.clear();
        for &(j, _) in mesh.incidences(i) {
            let f = &mesh.endpoints_at(j);
            let right = f.right.ok_or("incomplete assembly face")?;
            if f.left != right {
                outputs.push(if i == right { f.left } else { right });
            }
        }
        if outputs.is_empty() {
            continue;
        }
        outputs.push(i);
        peers.clear();
        peers.extend(outputs.iter().map(|&k| cells[k]));
        peers.sort_unstable();
        peers.dedup();
        sources.clear();
        for j in field.routing_owners(i) {
            row[j].extend_from_slice(&peers);
            sources.push(cells[j]);
        }
        sources.sort_unstable();
        sources.dedup();
        for &k in &outputs {
            column[k].extend_from_slice(&sources);
        }
    }
    let plan = |lists: Vec<Vec<usize>>| {
        HaloPlan::new(
            cells.to_vec(),
            lists.into_iter().enumerate().flat_map(|(i, mut ranks)| {
                ranks.sort_unstable();
                ranks.dedup();
                ranks.into_iter().map(move |r| (i, r))
            }),
        )
    };
    Ok((plan(row)?, plan(column)?))
}

/// For row i of A we consume each source j. Transpose row i lists
/// exactly the equations consuming i, so we can also determine all
/// destinations for our own values. Include structural zeros. Reversing
/// the two maps gives the adjoint without assuming symmetric stencils.
pub(super) fn peer_plan<'a>(
    cells: &'a [usize],
    size: usize,
    indices: &[usize],
    rows: &[Vec<(usize, Vec3)>],
    transpose: &[Vec<(usize, Vec3)>],
) -> Result<PeerPlan<'a>> {
    let mut needed = vec![false; cells.len()];
    let mut send = vec![Vec::new(); size];
    for &i in indices {
        for &(j, _) in &rows[i] {
            *needed.get_mut(j).ok_or("projection sample out of range")? = true;
        }
        for &(j, _) in &transpose[i] {
            let &rank = cells.get(j).ok_or("projection destination out of range")?;
            let out = send.get_mut(rank).ok_or("invalid projection peer")?;
            // Owned equations are traversed in canonical cell order.
            if out.last() != Some(&i) {
                out.push(i);
            }
        }
    }
    let wanted = needed
        .into_iter()
        .enumerate()
        .filter_map(|(i, use_it)| use_it.then_some(i))
        .collect();
    Ok(PeerPlan {
        owners: cells,
        wanted,
        send,
    })
}

/// Keep the same conditioning cutoff across ranks, including idle ranks.
/// A local maximum alone can miss a column small relative to another rank.
pub(super) fn check_scale(layout: &dyn Transport, diagonal: &[Vec3]) -> Result<()> {
    let local = diagonal.iter().flatten().copied().fold(0., f64::max);
    let ranks = layout.rank_count().get();
    let values = layout.exchange(&(0..ranks).collect::<Vec<_>>(), &|_| {
        Ok(local.to_le_bytes().to_vec())
    })?;
    let parsed = values
        .iter()
        .map(|v| {
            let bytes: [u8; 8] = v
                .as_slice()
                .try_into()
                .map_err(|_| "invalid column scale")?;
            let x = f64::from_le_bytes(bytes);
            if x.is_finite() && x >= 0. {
                Ok(x)
            } else {
                Err("nonfinite column scale")
            }
        })
        .collect::<std::result::Result<Vec<_>, _>>();
    let valid = parsed.as_ref().is_ok_and(|peaks| {
        let peak = peaks.iter().copied().fold(0., f64::max);
        peaks.len() == ranks
            && peaks.get(layout.local_rank()) == Some(&local)
            && !diagonal
                .iter()
                .flatten()
                .any(|&v| v > 0. && v < 1e-14 * peak)
    });
    let mut identity = vec![u8::from(valid)];
    identity.extend(values.iter().flatten());
    layout.agree_bytes(&identity)?;
    if !valid {
        return Err("invalid or poorly scaled distributed column".into());
    }
    Ok(())
}

struct Action<'a> {
    halo: Box<dyn RepeatedRows<3> + 'a>,
    slots: Vec<usize>,
}

impl<'a> Action<'a> {
    fn new(
        layout: &'a dyn Transport,
        name: &'static str,
        cells: &[usize],
        rows: &[Vec<(usize, Vec3)>],
    ) -> Result<Self> {
        let plan = HaloPlan::new(
            cells.to_vec(),
            rows.iter()
                .zip(cells)
                .flat_map(|(row, &rank)| row.iter().map(move |&(j, _)| (j, rank))),
        )?;
        Self::with_plan(layout, name, plan)
    }

    fn from_peers(
        layout: &'a dyn Transport,
        name: &'static str,
        plan: Result<PeerPlan<'_>>,
    ) -> Result<Self> {
        layout.agree_bytes(&[u8::from(plan.is_ok())])?;
        let plan = plan?;
        let mut slots = vec![usize::MAX; plan.owners.len()];
        for (k, &i) in plan.wanted.iter().enumerate() {
            slots[i] = k;
        }
        Ok(Self {
            halo: layout.repeat_peers(name, plan)?,
            slots,
        })
    }

    fn with_plan(layout: &'a dyn Transport, name: &'static str, plan: HaloPlan) -> Result<Self> {
        let mut slots = vec![usize::MAX; plan.owners().len()];
        for (k, i) in (0..slots.len())
            .filter(|&j| plan.wanted(j, layout.local_rank()))
            .enumerate()
        {
            slots[i] = k;
        }
        Ok(Self {
            halo: layout.repeat_vector(name, plan)?,
            slots,
        })
    }
}

pub(in super::super) struct Partitioned<'a> {
    operator: &'a ScreenedCurl,
    layout: &'a dyn Transport,
    pub(in super::super) indices: &'a [usize],
    row: Action<'a>,
    column: Action<'a>,
    gather: Box<dyn RepeatedRows<1> + 'a>,
    sum: Box<dyn RepeatedRows<1> + 'a>,
    root: bool,
}

impl<'a> Partitioned<'a> {
    pub(in super::super) fn new(
        operator: &'a ScreenedCurl,
        field: Option<&SharedFaceCurl3>,
        layout: &'a dyn Transport,
        cells: &[usize],
        indices: &'a [usize],
        root: usize,
    ) -> Result<Self> {
        let size = layout.rank_count().get();
        let rank = layout.local_rank();
        let valid = operator.pending.is_none()
            && !operator.uses_fourier()
            && operator.rows.len() == cells.len()
            && operator.transpose.len() == cells.len()
            && operator.restricted.as_ref().is_none_or(|ids| {
                ids == indices && field.is_some_and(|op| op.mesh().cell_count() == cells.len())
            })
            && root < size
            && indices
                .iter()
                .copied()
                .eq((0..cells.len()).filter(|&i| cells[i] == rank));
        let peers = layout.peer_vectors() && operator.restricted.is_some();
        layout.agree_bytes(&[
            u8::from(valid),
            u8::from(operator.restricted.is_some()),
            u8::from(peers),
        ])?;
        if !valid {
            return Err("invalid moving projection ownership or operator".into());
        }
        if operator.restricted.is_some() {
            check_scale(layout, &operator.diagonal)?;
        }
        let (row, column) = if peers {
            let (r, c) = (&operator.rows, &operator.transpose);
            (
                Action::from_peers(layout, "screen-row", peer_plan(cells, size, indices, r, c))?,
                Action::from_peers(
                    layout,
                    "screen-column",
                    peer_plan(cells, size, indices, c, r),
                )?,
            )
        } else if operator.restricted.is_some() {
            let (rows, cols) = subscriptions(field.ok_or("missing assembly support")?, cells)?;
            (
                Action::with_plan(layout, "screen-row", rows)?,
                Action::with_plan(layout, "screen-column", cols)?,
            )
        } else {
            (
                Action::new(layout, "screen-row", cells, &operator.rows)?,
                Action::new(layout, "screen-column", cells, &operator.transpose)?,
            )
        };
        let gather = layout.repeat_scalar(
            "screen-products",
            HaloPlan::new(cells.to_vec(), (0..cells.len()).map(|i| (i, root)))?,
        )?;
        let sum = layout.repeat_scalar(
            "screen-sum",
            HaloPlan::new(vec![root], (0..size).map(|r| (0, r)))?,
        )?;
        Ok(Self {
            operator,
            layout,
            indices,
            row,
            column,
            gather,
            sum,
            root: rank == root,
        })
    }

    /// The physical curl uses the order of face evaluation
    /// in the reference implementation. The assembled matrix uses the
    /// same support but is reserved for the normal equation.
    pub(in super::super) fn physical(
        &self,
        stage: &StageGeometry<'_>,
        raw: &[Vec3],
    ) -> Result<Vec<Vec3>> {
        let gathered = self.row.halo.apply(raw)?;
        let out = stage.magnetic.partial_field(
            &stage.epoch.support,
            self.indices,
            &self.row.slots,
            &gathered,
        );
        self.check(out.is_ok())?;
        out
    }

    fn columns(&self, weighted: &[Vec3]) -> Result<Vec<Vec3>> {
        let samples = self.column.halo.apply(weighted)?;
        let (slots, transpose, ids) = (&self.column.slots, &self.operator.transpose, self.indices);
        Ok(parallel::map_indexed(ids.len(), CELL_GRAIN, |i| {
            transpose[ids[i]].iter().fold([0.; 3], |acc, &(j, g)| {
                add(acc, cross(samples[slots[j]], g))
            })
        }))
    }
}

impl Normal for Partitioned<'_> {
    fn screen(&self) -> &ScreenedCurl {
        self.operator
    }
    fn owners(&self) -> Option<&[usize]> {
        Some(self.indices)
    }
    fn check(&self, valid: bool) -> Result<bool> {
        self.layout.agree_bytes(&[u8::from(valid)])?;
        Ok(valid)
    }
    fn product(&self, a: &[Vec3], b: &[Vec3]) -> Result<f64> {
        let dots: Vec<_> = a.iter().zip(b).map(|(&x, &y)| [dot(x, y)]).collect();
        let ordered = self.gather.apply(&dots)?;
        let value = [[ordered.iter().map(|x| x[0]).sum()]];
        let total = self.sum.apply(if self.root { &value } else { &[] })?;
        Ok(total[0][0])
    }
    fn direct(&self, x: &[Vec3]) -> Result<Vec<Vec3>> {
        let samples = self.row.halo.apply(x)?;
        let (slots, rows, ids) = (&self.row.slots, &self.operator.rows, self.indices);
        Ok(parallel::map_indexed(ids.len(), CELL_GRAIN, |i| {
            rows[ids[i]].iter().fold([0.; 3], |acc, &(j, g)| {
                add(acc, cross(g, samples[slots[j]]))
            })
        }))
    }
    fn adjoint(&self, x: &[Vec3]) -> Result<Vec<Vec3>> {
        let weighted: Vec<_> = x
            .iter()
            .zip(self.indices)
            .map(|(v, &i)| v.map(|a| self.operator.volumes[i] * a))
            .collect();
        self.columns(&weighted)
    }
    fn apply_normal(&self, x: &[Vec3], weighted: &mut [Vec3], out: &mut [Vec3]) -> Result<()> {
        for ((w, v), &i) in weighted.iter_mut().zip(self.direct(x)?).zip(self.indices) {
            *w = v.map(|a| self.operator.volumes[i] * a);
        }
        for (k, value) in self.columns(weighted)?.into_iter().enumerate() {
            let i = self.indices[k];
            let scale = self.operator.screen_scales.as_ref().map_or(1., |s| s[i]);
            out[k] = std::array::from_fn(|j| {
                value[j] + (scale * self.operator.diagonal[i][j]) * x[k][j]
            });
        }
        Ok(())
    }
}
