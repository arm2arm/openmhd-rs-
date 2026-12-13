//! Live diagnostic only. Retain the three-dimensional fixed gas grid,
//! but replace gravity in both kicks with the exact layer model.
use super::{Catalogue, Layer, MEAN, ParticleMesh, Point, coupled};
use coupled::{Execution, Field};
use mhd_vector_pot::moving3::{FaceReconstruction3, Result};

struct Slabs {
    face: FaceReconstruction3,
    n: usize,
    eps: f64,
}

impl Slabs {
    fn catalogue(&self, list: &[Point]) -> Result<Catalogue> {
        let n = self.n;
        let cells = n.pow(3);
        if list.len() != 2 * cells {
            return Err("wrong number of plane carriers".into());
        }
        let mut mass = vec![0.; 2 * n];
        let mut x = Vec::with_capacity(2 * n);
        for (j, p) in list.iter().enumerate() {
            let i = (j / cells) * n + j % n;
            let position = p.position()[0];
            if j % cells < n {
                x.push(position);
            }
            let reference = &list[(j / cells) * cells + j % n];
            let dx = position - reference.position()[0];
            let [_, vy, vz] = p.canonical_momentum();
            if (dx - dx.round()).abs() > 1e-12
                || (p.mass() / reference.mass() - 1.).abs() > 1e-10
                || (j < cells
                    && (position - (j % n) as f64 / n as f64 - 0.5 / n as f64).abs() > 1e-12)
                || (p.canonical_momentum()[0] - reference.canonical_momentum()[0]).abs() > 1e-10
                || vy.abs().max(vz.abs()) > 1e-10
            {
                return Err("transverse symmetry lost in layer diagnostic".into());
            }
            mass[i] += p.mass();
        }
        if (mass.iter().sum::<f64>() - MEAN).abs() > 1e-12 {
            return Err("invalid mass in layer diagnostic".into());
        }
        Ok(Catalogue {
            n,
            eps: self.eps,
            x,
            mass,
        })
    }
}

impl Execution for Slabs {
    fn reconstruction(&self) -> FaceReconstruction3 {
        self.face
    }

    fn field(&self, _mesh: &ParticleMesh, list: &[Point]) -> Result<Field> {
        let c = self.catalogue(list)?;
        let n = self.n;
        let layer = Layer::new(self.eps, n);
        let g = layer.evaluate(&c.x, &c.mass, true);
        let phi: Vec<_> =
            c.x.iter()
                .enumerate()
                .map(|(i, &x)| layer.sample(&c, x, i < n))
                .collect();
        let faces: Vec<_> = (0..n)
            .map(|i| layer.sample(&c, (i + 1) as f64 / n as f64, false))
            .collect();
        let impulse: f64 = g.iter().zip(&c.mass).map(|(a, m)| a * m).sum();
        if impulse.abs() > 1e-10
            || (0..n).any(|i| {
                let predicted = (faces[(i + n - 1) % n] - faces[i]) * n as f64;
                (g[i] - predicted).abs() > 1e-10
            })
        {
            return Err("inconsistent layer impulse or face potential".into());
        }
        let energy = 0.5 * phi.iter().zip(&c.mass).map(|(v, m)| v * m).sum::<f64>();
        let index = |j: usize| (j / n.pow(3)) * n + j % n;
        Ok(Field {
            force: (0..list.len()).map(|j| [g[index(j)], 0., 0.]).collect(),
            potential: (0..list.len()).map(|j| phi[index(j)]).collect(),
            layer_faces: Some(faces),
            mesh: energy,
            self_term: 0.,
            tree: 0.,
            groups: 0,
            pair_count: 0,
        })
    }
}

/// Only this executable can read these checkpoints. Its CLI always
/// uses the same fixed-grid hydro, layer work and initial conditions.
pub(super) fn run(args: &[String]) -> Result<()> {
    let (face, args) = match args {
        [flag, rest @ ..] if flag == "--limited-linear" => {
            (FaceReconstruction3::LimitedLinear, rest)
        }
        _ => (FaceReconstruction3::CartesianDriftHlld, args),
    };
    let [side, steps, length, tail @ ..] = args else {
        return Err(
            "expected [--limited-linear] SIDE STEPS EPS and optional segment or resume flags"
                .into(),
        );
    };
    let n: usize = side.parse()?;
    let count: usize = steps.parse()?;
    let eps: f64 = length.parse()?;
    // The finer spatial comparison keeps the physical smoothing fixed.
    if !(matches!(n, 8 | 16) || (n == 32 && eps == 1. / 16.))
        || !matches!(count, 192 | 384)
        || ![1. / 8., 1. / 16., 1. / 32.].contains(&eps)
    {
        return Err("unsupported layer controls".into());
    }
    // The setup still allocates the same PM plan as the comparison.
    // Slabs::field never evaluates that plan or an octree.
    let mut input = [
        "crossing",
        side,
        "64",
        steps,
        "0",
        "--softening",
        length,
        "--face-work",
    ]
    .map(str::to_owned)
    .to_vec();
    input.extend_from_slice(tail);
    coupled::run(&input, &Slabs { n, eps, face })
}

#[cfg(test)]
mod tests {
    use super::*;
    use cosmology::{EntityId, ParticleId};

    #[test]
    fn only_a_transversely_uniform_catalogue_can_use_layer_gravity() -> Result<()> {
        let model = Slabs {
            face: FaceReconstruction3::CartesianDriftHlld,
            n: 8,
            eps: 1. / 16.,
        };
        let count = model.n.pow(3);
        let mut list = Vec::new();
        for j in 0..2 * count {
            let x = ((j % 8) as f64 + if j < count { 0.5 } else { 0. }) / 8.;
            list.push(Point::from_canonical_momentum(
                ParticleId::new(EntityId::new(1 + (j / count) as u64, (j % count) as u64)),
                MEAN / (2 * count) as f64,
                [x, 0., 0.],
                [0.; 3],
            )?);
        }
        let mesh = ParticleMesh::gaussian_split_tsc(64, 1., model.eps)?;
        let f = model.field(&mesh, &list)?;
        assert!(
            f.force
                .iter()
                .all(|v| v[0].abs() < 1e-10 && v[1..] == [0., 0.])
        );
        let p = &list[count + 8];
        list[count + 8] =
            Point::from_canonical_momentum(p.id(), p.mass(), [0.01, 0., 0.], [0.; 3])?;
        assert!(model.field(&mesh, &list).is_err());
        Ok(())
    }
}
