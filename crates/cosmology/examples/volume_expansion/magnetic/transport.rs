//! Integrated gravitational work between two synchronized magnetic states.
//! The opening kick is kinetic. The closing kick supplies the rest of the
//! work on the gas, retaining the original acceleration on both species.
use super::*;
use cosmology::VolumeSnapshot;
use moving_mesh::three_d::ValidatedGeometry3;

pub(super) struct Opening {
    geometry: ValidatedGeometry3,
    mass: [f64; N],
    points: Vec<Point>,
}

pub(super) struct Payment {
    pub text: String,
    pub point_work: f64,
}

fn share(
    work: &mut [f64; N],
    potential: &[f64; N],
    from: usize,
    to: usize,
    mass: f64,
) -> Result<()> {
    check(
        from < N && to < N && from != to && mass.is_finite(),
        "invalid mass exchange",
    )?;
    let half = 0.5 * mass * (potential[from] - potential[to]);
    work[from] += half;
    work[to] += half;
    Ok(())
}

impl Opening {
    pub fn capture(run: &Evolution) -> Self {
        Self {
            geometry: run.gas.geometry().clone(),
            mass: from_fn(|j| run.gas.cells()[j].conserved[0]),
            points: run.points.clone(),
        }
    }

    pub fn close(
        self,
        pm: &ParticleMesh,
        run: &mut Evolution,
        t: Interval,
        forces: [&Force; 2],
        stage: &StageReport3,
        kick: &mut Kick,
    ) -> Result<Payment> {
        let gas = &mut run.gas;
        let i = run.step + 1;
        let mass: [f64; N] = from_fn(|j| gas.cells()[j].conserved[0]);
        let snapshots = [
            VolumeSnapshot {
                geometry: &self.geometry,
                masses: &self.mass,
                particles: &self.points,
            },
            VolumeSnapshot {
                geometry: gas.geometry(),
                masses: &mass,
                particles: &run.points,
            },
        ];
        let crossed = pm.treepm_between_volumes(snapshots, 1., 0, NODE_LIMIT, WORK_LIMIT)?;
        let a = 0.5 * (t.a + t.b);
        let phi = |side: usize, id: usize| {
            0.5 * a * (forces[side].value.gas_potential[id] + crossed.gas[side][id])
        };
        let motion: [f64; N] =
            from_fn(|j| -0.5 * (mass[j] + self.mass[j]) * (phi(1, j) - phi(0, j)));
        let mean = from_fn(|j| 0.5 * (phi(0, j) + phi(1, j)));
        let mut face = [0.; N];
        for (key, f) in &stage.exchanges {
            let FaceKey3::Interior { lo, hi, .. } = key else {
                return Err("nonperiodic gas exchange".into());
            };
            share(
                &mut face,
                &mean,
                lo.entity().counter() as usize,
                hi.entity().counter() as usize,
                f[0],
            )?;
        }
        // Independent point-only and gas–point energies. Use particle
        // potentials at each endpoint to extract the same-epoch cross terms.
        let [h0, h1]: [f64; 2] = from_fn(|k| crossed.point_pm[k] + forces[k].value.short_points);
        let [c00, c11]: [f64; 2] = from_fn(|k| {
            snapshots[k]
                .particles
                .iter()
                .zip(&forces[k].value.particle_potential)
                .map(|(p, phi)| p.mass() * phi)
                .sum::<f64>()
                - 2. * [h0, h1][k]
        });
        let [c01, c10] = crossed.cross;
        let point_work = -a * (h1 - h0 + 0.5 * (c11 - c00 + c01 - c10));
        let volume_work: f64 = motion.iter().chain(&face).sum();
        let delta = a * (forces[1].value.energy() - forces[0].value.energy());
        check(
            (delta + volume_work + point_work).abs() <= 1e-11,
            "crossed potential work",
        )?;

        let before = gas.cells().to_vec();
        let close: [f64; N] = from_fn(|j| motion[j] + face[j] - kick.cell[j]);
        let field = &forces[1].value.acceleration.gas;
        gas.kick_synchronized_mhd_with_work(field, t.k1, &close)?;
        let mut text = String::new();
        row(
            &mut text,
            &format!("PAIR i={i} evaluations={}", crossed.evaluations),
            "h0 h1 c00 c11 c01 c10 point_work volume_work",
            &[h0, h1, c00, c11, c01, c10, point_work, volume_work],
        )?;
        for j in 0..N {
            let x = before[j].conserved;
            let y = gas.cells()[j].conserved;
            let applied = y[4] - x[4];
            let kinetic = t.k1 * dot(field[j], from_fn(|k| 0.5 * (x[k + 1] + y[k + 1])));
            kick.work += applied;
            kick.error += (applied - close[j]).abs();
            row(
                &mut text,
                &format!("OWNER i={i} id={j}"),
                "cross0 cross1 motion transfer opening kinetic closing",
                &[
                    crossed.gas[0][j],
                    crossed.gas[1][j],
                    motion[j],
                    face[j],
                    kick.cell[j],
                    kinetic,
                    applied,
                ],
            )?;
        }
        check(
            (kick.work - volume_work).abs() <= 1e-11,
            "applied volume work",
        )?;
        Ok(Payment { text, point_work })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn oriented_face_is_gauge_invariant_and_shared() -> Result<()> {
        let mut x = [0.; N];
        let mut y = x;
        let mut p = x;
        p[7] = 3.;
        p[11] = -1.;
        share(&mut x, &p, 7, 11, 0.125)?;
        share(&mut y, &p.map(|v| v - 20.), 11, 7, -0.125)?;
        assert_eq!(x, y);
        assert_eq!(x[7], 0.25);
        assert_eq!(x[11], 0.25);
        assert_eq!(x.iter().sum::<f64>(), 0.5);
        assert!(share(&mut x, &p, 0, 0, 1.).is_err());
        assert!(share(&mut x, &p, 0, N, 1.).is_err());
        assert!(share(&mut x, &p, 0, 1, f64::NAN).is_err());
        assert_eq!(x, y);
        Ok(())
    }
}
