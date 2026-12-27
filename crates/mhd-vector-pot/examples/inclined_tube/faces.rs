//! Report the smoothness of both inputs to Heun, including the predictor.
//! The rectangular lattice has at least 16 distinct owners along every axis.
use super::*;
use mhd_core::Primitive;
use mhd_vector_pot::moving3::PredictorState3;

pub(super) fn baseline() -> CoupledMethods3 {
    CoupledMethods3 {
        face: FaceReconstruction3::CartesianDriftHlld,
        correction: InductionCorrection3::MeshScaledResidual,
        ..CoupledMethods3::default()
    }
}

#[derive(Clone, Copy)]
pub(super) struct Case<'a> {
    pub name: &'a str,
    pub steps: usize,
    pub methods: CoupledMethods3,
    pub audit: bool,
}

impl<'a> Case<'a> {
    pub fn parse(name: &'a str, steps: &str) -> Result<Self> {
        use FaceReconstruction3::*;
        let mut methods = baseline();
        match name {
            "drift" => (),
            "resolved" => methods.face = CartesianResolvedHlld,
            "cold" => methods.face = CartesianColdHlld,
            "compact" => methods.face = CompactCellAveragesHlld,
            "linear" => methods.face = LimitedLinear,
            "screened" => methods.correction = InductionCorrection3::Screened,
            _ => return Err("unknown tube profile".into()),
        }
        let steps = match steps {
            "64" => SHORT,
            "512" => CROSSING / 2,
            _ => return Err("expected 64 or 512 steps".into()),
        };
        Ok(Self {
            name,
            steps,
            methods,
            audit: false,
        })
    }
}

// Independently evaluate the dimensionless neighbour differences used by
// moving3/cartesian.rs. A slip speed cannot affect the line at unit weight.
fn jump(a: Primitive, b: Primitive) -> f64 {
    let rho = a.density.min(b.density);
    let p = a.pressure.min(b.pressure);
    let mut j = ((a.density - b.density).abs() / rho).max((a.pressure - b.pressure).abs() / p);
    for k in 0..3 {
        j = j
            .max((a.velocity[k] - b.velocity[k]).abs() * (rho / p).sqrt())
            .max((a.magnetic[k] - b.magnetic[k]).abs() / p.sqrt());
    }
    j
}

pub(super) fn measure(gas: &[Primitive]) -> Result<(f64, f64, usize)> {
    let n = N as usize;
    if gas.len() != 2 * n.pow(3) {
        return Err("incomplete rectangular tube".into());
    }
    let mut max_jump: f64 = 0.;
    let mut reduced = 0;
    for (i, &a) in gas.iter().enumerate() {
        for (size, stride) in [(n, 1), (n, n), (2 * n, n * n)] {
            let j = if (i / stride + 1).is_multiple_of(size) {
                i - (size - 1) * stride
            } else {
                i + stride
            };
            let x = jump(a, gas[j]);
            if !x.is_finite() {
                return Err("nonfinite tube jump".into());
            }
            max_jump = max_jump.max(x);
            reduced += usize::from((2. - 32. * x).clamp(0., 1.) < 1.);
        }
    }
    Ok((max_jump, (2. - 32. * max_jump).clamp(0., 1.), reduced))
}

pub(super) fn predicted(state: &PredictorState3) -> Result<(f64, f64, usize)> {
    if state.cells.len() != state.field.len() {
        return Err("incomplete predictor field".into());
    }
    let eos = IdealGas::new(GAMMA)?;
    let volume = f64::from(N).powi(-3);
    let gas = state
        .cells
        .iter()
        .zip(&state.field)
        .map(|(cell, b)| eos.recover(cell.conserved.map(|q| q / volume), *b))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    measure(&gas)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn isolated_methods_and_endpoints() -> Result<()> {
        assert_eq!(Case::parse("drift", "64")?.methods, baseline());
        let screened = Case::parse("screened", "512")?;
        assert_eq!(screened.steps, 512);
        assert_eq!(
            screened.methods,
            CoupledMethods3 {
                correction: InductionCorrection3::Screened,
                ..baseline()
            }
        );
        for name in ["resolved", "cold", "compact", "linear"] {
            let m = Case::parse(name, "512")?.methods;
            assert_ne!(m.face, baseline().face);
            assert_eq!(
                m,
                CoupledMethods3 {
                    face: m.face,
                    ..baseline()
                }
            );
        }
        assert!(Case::parse("drift", "1024").is_err());
        assert!(Case::parse("unknown", "64").is_err());
        Ok(())
    }

    #[test]
    fn periodic_jump_counts_and_thresholds() -> Result<()> {
        let flat = Primitive {
            density: 1.,
            pressure: 4.,
            velocity: FLOW,
            magnetic: [0.; 3],
        };
        let mut gas = vec![flat; 2 * N.pow(3) as usize];
        assert_eq!(measure(&gas)?, (0., 1., 0));
        gas[0].magnetic[1] = 1. / 16.;
        assert_eq!(measure(&gas)?, (1. / 32., 1., 0));
        gas[0].velocity[2] += 3. / 32.;
        assert_eq!(measure(&gas)?, (3. / 64., 0.5, 6));
        gas[0].density = 1.25;
        assert_eq!(measure(&gas)?, (0.25, 0., 6));
        gas.pop();
        assert!(measure(&gas).is_err());
        Ok(())
    }
}
