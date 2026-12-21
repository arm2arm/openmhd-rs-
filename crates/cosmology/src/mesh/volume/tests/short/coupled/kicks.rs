use super::*;
use crate::{TreePmKicks, VolumeKickBins};

#[test]
fn rejects_stale_identities_invalid_split_tick_and_limits() -> Result<()> {
    let g = geometry(2, 0., [0.; 3]);
    let p = particles()?;
    let bins = VolumeKickBins::new(&g, &[1; 8], &p, &[0, 1, 1])?;
    let pm = mesh();
    for invalid in [
        ParticleMesh::new(32, 2.)?,
        ParticleMesh::gaussian_split_tsc(32, 2., 0.01)?,
    ] {
        assert!(TreePmKicks::new(&invalid, &bins, G, 0, NODES, WORK).is_err());
    }
    assert!(TreePmKicks::new(&pm, &bins, 0., 0, NODES, WORK).is_err());
    let mut trial = TreePmKicks::new(&pm, &bins, G, 0, NODES, 1)?;
    let mut wrong = p.clone();
    wrong.swap(0, 1);
    assert!(trial.evaluate(&g, &MASS, &wrong, 0).is_err());
    assert!(trial.evaluate(&g, &MASS, &p, 1).is_err());
    assert_eq!(trial.evaluate(&g, &MASS, &p, 0), Err(Error::Allocation));
    assert_eq!(trial.evaluate(&g, &MASS, &p, 0), Err(Error::Allocation));
    Ok(())
}

#[test]
#[ignore = "matched volume short integrals at five frozen boundaries"]
fn frozen_impulse_and_equal_clocks() -> Result<()> {
    let g = geometry(2, 0., [0.; 3]);
    let p = particles()?;
    let pm = mesh();
    let map = pm.treepm_volume_long(&g, NODES)?;
    let full = map.treepm_reference(&g, &MASS, &p, G, 0, WORK)?;
    let steps = VolumeKickBins::new(&g, &[0; 8], &p, &[0; 3])?;
    let mut uniform = TreePmKicks::new(&pm, &steps, G, 0, NODES, full.evaluations)?;
    let mut bad = MASS;
    bad[1] = 0.;
    assert!(uniform.evaluate(&g, &bad, &p, 0).is_err());
    for tick in 0..=1 {
        let v = uniform.evaluate(&g, &MASS, &p, tick)?;
        assert_eq!(v.binding, Some(full.energy()));
        assert_eq!(v.weighted, full.acceleration);
        assert_eq!(v.long_solves, 1);
        assert_eq!(v.short_evaluations, full.evaluations);
        assert!(uniform.evaluate(&g, &MASS, &p, tick).is_err());
    }
    assert!(uniform.evaluate(&g, &MASS, &p, 2).is_err());
    let levels = [0, 1, 0, 1, 0, 1, 0, 1];
    let bins = VolumeKickBins::new(&g, &levels, &p, &[0, 1, 0])?;
    let mut mixed = TreePmKicks::new(&pm, &bins, G, 0, NODES, WORK)?;
    let mut integrated = [[0.; 3]; 11];
    let mut largest = 0_f64;
    let mut solves = 0;
    for tick in 0..=2 {
        let k = mixed.evaluate(&g, &MASS, &p, tick)?;
        assert_eq!(k.binding, (tick != 1).then_some(full.energy()));
        let field = &k.weighted;
        let mut net = [0.; 3];
        let m = MASS.into_iter().chain(p.iter().map(ComovingParticle::mass));
        let coeff = if tick == 1 { 0.5 } else { 0.25 };
        for ((target, a), mass) in integrated
            .iter_mut()
            .zip(field.gas.iter().chain(&field.particles))
            .zip(m)
        {
            for j in 0..3 {
                net[j] += mass * a[j];
                target[j] += coeff * a[j];
            }
        }
        largest = largest.max(max_abs(net));
        solves += k.long_solves;
    }
    let error = max_abs(
        integrated
            .iter()
            .zip(
                full.acceleration
                    .gas
                    .iter()
                    .chain(&full.acceleration.particles),
            )
            .map(|(x, y)| difference(x, y)),
    );
    eprintln!("TREEPM_FROZEN {solves} {largest:.17e} {error:.17e}");
    assert_eq!(solves, 6);
    assert!(error < 2e-11 && largest < 2e-11);
    Ok(())
}
