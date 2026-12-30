//! Exact reference only. Separate temporal quadrature on frozen endpoint
//! cells from its interaction with geometry and from moving-volume work.
use super::{
    Gas, RefState, Sections, Stage, Terms, Transfer, V, Vec3, accumulate, analytic, change,
    composition,
};
use crate::gas::planar::column;

pub(in crate::gas::planar) struct Audit {
    off_diagonal: [Sections; 2],
    stationary: Vec<Vec3>,
    reference: RefState,
    worst: f64,
}

impl Audit {
    pub(in crate::gas::planar) fn new(
        gas: &Gas,
        stage: &Stage<'_>,
        ids: &[(usize, u64)],
        reference: RefState,
        t: f64,
    ) -> Self {
        let centre: Vec<_> = ids
            .iter()
            .filter_map(|&(i, name)| matches!(column(name), 47 | 48).then_some(i))
            .collect();
        assert_eq!(centre.len(), 128);
        let off_diagonal = [
            Sections::new(
                &gas.mesh,
                &gas.sites,
                gas.domain,
                &centre,
                (t + stage.dt) * reference.s,
            ),
            Sections::new(
                stage.mesh,
                stage.sites,
                gas.domain,
                &centre,
                t * reference.s,
            ),
        ];
        Self {
            off_diagonal,
            stationary: vec![[0.; 3]; gas.len()],
            reference,
            worst: 0.,
        }
    }

    pub(in crate::gas::planar) fn split(
        &mut self,
        gas: &Gas,
        stage: &Stage<'_>,
        diagonal: &[Sections; 2],
        transfer: &Transfer,
        i: usize,
    ) -> [Terms; 3] {
        let q00 = transfer.start.target;
        let q11 = transfer.end.target;
        let [q01, q10] = self
            .off_diagonal
            .each_ref()
            .map(|q| composition(q.volumes[i], self.reference));
        // Split the negative endpoint difference into symmetric differences
        // in time at fixed geometry and in geometry at fixed time.
        let mut frozen = std::array::from_fn(|k| 0.5 * ((q00[k] - q01[k]) + (q10[k] - q11[k])));
        let mut interaction = [0.; 5];
        let mut moving = std::array::from_fn(|k| 0.5 * ((q00[k] - q10[k]) + (q01[k] - q11[k])));
        for (j, mesh) in [&gas.mesh, stage.mesh].into_iter().enumerate() {
            for &k in mesh.faces_of(i) {
                let k = k as usize;
                let face = mesh.faces[k];
                let weight = if face.left as usize == i { -0.25 } else { 0.25 } * stage.dt;
                let a = diagonal[j].faces[k];
                let b = self.off_diagonal[j].faces[k];
                let same = analytic(face, a, &self.stationary, self.reference);
                let other = analytic(face, b, &self.stationary, self.reference);
                let ale = analytic(face, a, stage.speeds[j], self.reference);
                accumulate(&mut frozen, same, weight);
                accumulate(&mut frozen, other, weight);
                accumulate(&mut interaction, same, weight);
                accumulate(&mut interaction, other, -weight);
                accumulate(&mut moving, ale, 2. * weight);
                accumulate(&mut moving, same, -2. * weight);
            }
        }
        let parts = [frozen, interaction, moving].map(|q| change(q00, q11, q));
        for (k, target) in transfer.terms[3].into_iter().enumerate() {
            let sum = parts.iter().map(|part| part[k]).sum::<f64>();
            self.worst = self.worst.max((sum - target).abs() / V);
        }
        parts
    }

    pub(in crate::gas::planar) fn report(&self, step: usize) {
        let geometry = self
            .off_diagonal
            .iter()
            .flat_map(|x| x.worst)
            .fold(0.0, f64::max);
        assert!(geometry <= 1e-10 && self.worst <= 1e-10);
        println!("CUTS {step} {geometry:.16e} {:.16e}", self.worst);
    }
}
