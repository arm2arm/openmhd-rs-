//! Test-only intervention at Riemann input for the inclined tube.
//! See benchmarks/m2/inclined-tube/magnetic-traces/PROTOCOL.md.
use super::*;

#[derive(Clone, Copy, PartialEq)]
pub(in crate::moving3) enum Part {
    Line,
    Mean,
    Jump,
    Both,
}

impl Part {
    fn select(self, line: [Vec3; 2], compact: [Vec3; 2]) -> [Vec3; 2] {
        let ([a, b], [c, d]) = match self {
            Self::Line => return line,
            Self::Both => return compact,
            Self::Mean => (compact, line),
            Self::Jump => (line, compact),
        };
        let mean = add(a, b).map(|x| 0.5 * x);
        let half = sub(d, c).map(|x| 0.5 * x);
        [sub(mean, half), add(mean, half)]
    }
}

pub(in crate::moving3) struct Replay {
    part: Part,
    material: Vec<[Primitive; 2]>,
}

impl Replay {
    /// Recover gas on Drift's original conserved rows, including its original
    /// magnetic energy. Recovering it on the replay rows can change the face
    /// pressure even if each cell's thermal pressure stays fixed.
    pub(in crate::moving3) fn new(
        part: Part,
        epoch: &Epoch,
        model: &Model3,
        reference: &Rates,
        closed: &Closure,
    ) -> Result<Self> {
        let g = epoch.support.geometry();
        let mesh = epoch.magnetic.samples().mesh();
        let fits = epoch.face_fits.as_ref().ok_or("missing tube fits")?;
        let lines = epoch.lines.as_ref().ok_or("missing tube lines")?;
        if fits.reconstruction != FaceReconstruction3::CartesianDriftHlld
            || epoch.incoming.is_some()
            || epoch.translation.is_some()
            || reference.average_rows.len() != mesh.cell_count()
            || closed.gas.len() != mesh.cell_count()
        {
            return Err("unmatched Drift reference".into());
        }
        let averages = stencil::Rows(&reference.average_rows, None);
        let q: Vec<_> = closed.gas.iter().copied().map(pack).collect();
        let traces = fits.reconstruct(&epoch.fits, &averages, None)?;
        let material = parallel::map(mesh.face_count(), |j| -> Result<_> {
            let f = mesh.face_at(j);
            let l = f.left;
            let (r, dl, dr) = side(mesh, l, j, true);
            let pair = traces.pair([l, r], [dl, dr], g.local_face(j)?.covariance()?)?;
            let slip = cartesian::slip_weight(
                dot(model.reference_velocity, f.normal),
                0.,
                model.eos.gamma(),
                q[l],
                q[r],
            );
            let [left, right] = lines.traces(j, &q, &averages, pair, slip, 0.);
            let gas = |[rho, x, y, z, e, bx, by, bz]: [f64; 8]| {
                model.eos.recover([rho, x, y, z, e], [bx, by, bz])
            };
            Ok([gas(left)?, gas(right)?])
        })
        .into_iter()
        .collect::<Result<_>>()?;
        Ok(Self { part, material })
    }

    pub(super) fn replace(
        &self,
        face: usize,
        line: [Primitive; 2],
        compact: [[f64; 8]; 2],
    ) -> [Primitive; 2] {
        let b = self.part.select(
            line.map(|s| s.magnetic),
            compact.map(|s| [s[5], s[6], s[7]]),
        );
        std::array::from_fn(|i| Primitive {
            magnetic: b[i],
            ..self.material[face][i]
        })
    }
}

pub(super) fn check(weights: [f64; 5], fallback: usize) -> Result<()> {
    if weights != [1., 1., 0., 0., 0.] || fallback != 0 {
        return Err("tube face transport or pressure weighting changed".into());
    }
    Ok(())
}

#[test]
fn trace_parts() {
    let line = [[1., 3., 5.], [3., 7., 1.]];
    let compact = [[7., 1., 3.], [1., 3., 5.]];
    assert_eq!(Part::Line.select(line, compact), line);
    assert_eq!(Part::Both.select(line, compact), compact);
    assert_eq!(
        Part::Mean.select(line, compact),
        [[3., 0., 6.], [5., 4., 2.]]
    );
    assert_eq!(
        Part::Jump.select(line, compact),
        [[5., 4., 2.], [-1., 6., 4.]]
    );
    let flipped = |[l, r]: [Vec3; 2]| [r, l];
    for part in [Part::Line, Part::Both, Part::Mean, Part::Jump] {
        assert_eq!(
            flipped(part.select(line, compact)),
            part.select(flipped(line), flipped(compact))
        );
    }
}

#[test]
fn changed_weights() {
    let target = [1., 1., 0., 0., 0.];
    check(target, 0).unwrap();
    assert!(check(target, 1).is_err());
    for i in 0..5 {
        let mut bad = target;
        bad[i] = 0.25;
        assert!(check(bad, 0).is_err());
    }
}
