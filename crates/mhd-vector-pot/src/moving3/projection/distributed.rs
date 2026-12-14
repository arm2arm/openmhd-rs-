//! Screened induction in owner order. Keep the actual Krylov vectors
//! local. Reuse exchanges for the row and adjoint actions throughout
//! both solves. Scalar products retain the full reference summation order.
use super::*;
use parallel::halo::{HaloPlan, RepeatedRows};
use stage::routing::Transport;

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
        let mut slots = vec![usize::MAX; cells.len()];
        for (k, i) in (0..cells.len())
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
        layout: &'a dyn Transport,
        cells: &[usize],
        indices: &'a [usize],
        root: usize,
    ) -> Result<Self> {
        let size = layout.rank_count().get();
        let rank = layout.local_rank();
        let valid = !operator.uses_fourier()
            && operator.rows.len() == cells.len()
            && root < size
            && indices
                .iter()
                .copied()
                .eq((0..cells.len()).filter(|&i| cells[i] == rank));
        layout.agree_bytes(&[u8::from(valid)])?;
        if !valid {
            return Err("invalid moving projection ownership or operator".into());
        }
        let row = Action::new(layout, "screen-row", cells, &operator.rows)?;
        let column = Action::new(layout, "screen-column", cells, &operator.transpose)?;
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
    fn global(&self, i: usize) -> usize {
        self.indices[i]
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
