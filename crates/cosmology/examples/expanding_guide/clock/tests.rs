use super::*;

const WAVE: Case = Case::Warm {
    magnetic: true,
    side: 8,
    steps: 32,
};
const GRID: Grid = Grid::PlanesVolume;
const POLICY: ShortClock = ShortClock::Adaptive {
    eta: 1.9e-8,
    maximum_bin: 8,
};

fn ready(policy: Option<ShortClock>) -> Result<(State, ParticleMesh, Field)> {
    let mut s = State::initial(WAVE, GRID)?;
    s.clock = policy;
    let mesh =
        ParticleMesh::gaussian_split_tsc(32, 1., EPS)?.with_octree(0., Multipole::Quadrupole)?;
    let f = s.field(&mesh)?;
    Ok((s, mesh, f))
}

#[test]
fn dark_clock_only_for_explicit_volume_request() -> Result<()> {
    for line in [
        "--dark-adaptive 0 8 --planes-volume warm-guide 8 32",
        "--dark-adaptive NaN 8 --planes-volume warm-guide 8 32",
        "--dark-adaptive 1.9e-8 8 --planes-product warm-guide 8 32",
        "--dark-uniform 17 --fixed-volume guide 32",
        "--dark-uniform 1 --dark-uniform 2 --planes-volume guide 32",
    ] {
        assert!(
            parse(
                &line
                    .split_whitespace()
                    .map(str::to_string)
                    .collect::<Vec<_>>()
            )
            .is_err()
        );
    }
    let args = [
        "--dark-adaptive",
        "1.9e-8",
        "8",
        "--planes-volume",
        "warm-guide",
        "8",
        "32",
    ]
    .map(str::to_owned);
    assert_eq!(parse(&args)?, (Some(POLICY), GRID, WAVE));
    assert_eq!(parse(&args[3..])?, (None, GRID, WAVE));
    Ok(())
}

#[test]
fn split_retains_only_parent_forces_and_matches_common_step() -> Result<()> {
    let (mut original, pm, all) = ready(None)?;
    let (mut split, _, f) = ready(Some(ShortClock::Uniform(0)))?;
    let short = pm.tree_short(&split.dm, 1.)?;
    let parent = f.parent(split.clock)?;
    assert_eq!(all.acceleration, f.acceleration);
    let n = WAVE.cells();
    assert_eq!(parent[..n], all.acceleration[..n]);
    for i in 0..n {
        for k in 0..3 {
            assert!(
                (parent[n + i][k] + short.acceleration[i][k] - all.acceleration[n + i][k]).abs()
                    < 1e-12
            );
        }
    }
    let (_, a) = original.advance(&pm, &all)?;
    let (_, b, record) = split.interval(&pm, &f)?;
    assert_eq!(record.unwrap().levels.len(), 1);
    assert!((a[10] - b[10]).abs() < 1e-12);
    for (l, r) in original.dm.iter().zip(split.dm) {
        for k in 0..3 {
            assert!((l.position()[k] - r.position()[k]).abs() < 1e-12);
            assert!((l.canonical_momentum()[k] - r.canonical_momentum()[k]).abs() < 1e-12);
        }
    }
    Ok(())
}

#[test]
fn adaptive_mixed_live_restart_and_policy_rejection() -> Result<()> {
    let (mut s, pm, f) = ready(Some(POLICY))?;
    let (f, _, step) = s.interval(&pm, &f)?;
    let levels = step.unwrap().levels;
    assert!(levels.iter().filter(|l| l.particles > 0).count() >= 3);
    assert!(levels.iter().filter(|l| l.absolute_work > 0.).count() >= 2);
    let saved = s.checkpoint()?;
    for option in [
        None,
        Some(ShortClock::Uniform(0)),
        Some(ShortClock::Adaptive {
            eta: 2e-8,
            maximum_bin: 8,
        }),
        Some(ShortClock::Adaptive {
            eta: 1.9e-8,
            maximum_bin: 7,
        }),
    ] {
        assert!(State::restore_clock(WAVE, GRID, option, &saved).is_err());
    }
    let mut corrupt = saved.clone();
    let i = corrupt.len() / 2;
    corrupt[i] ^= 1;
    assert!(State::restore_clock(WAVE, GRID, Some(POLICY), &corrupt).is_err());
    let mut r = State::restore_clock(WAVE, GRID, Some(POLICY), &saved)?;
    let rf = r.field(&pm)?;
    let (_, x, a) = s.interval(&pm, &f)?;
    let (_, y, b) = r.interval(&pm, &rf)?;
    assert_eq!(x.map(f64::to_bits), y.map(f64::to_bits));
    assert_eq!(a.unwrap().record(2)?, b.unwrap().record(2)?);
    assert_eq!(s.checkpoint()?, r.checkpoint()?);
    Ok(())
}

#[test]
fn rejected_dark_step_restores_magnetic_slab() -> Result<()> {
    let (mut s, pm, f) = ready(Some(ShortClock::Adaptive {
        eta: 1.9e-8,
        maximum_bin: 0,
    }))?;
    let saved = s.checkpoint()?;
    assert!(s.interval(&pm, &f).is_err());
    assert_eq!(saved, s.checkpoint()?);
    s.clock = Some(POLICY);
    let (mut other, _, other_field) = ready(Some(POLICY))?;
    s.interval(&pm, &f)?;
    other.interval(&pm, &other_field)?;
    assert_eq!(s.checkpoint()?, other.checkpoint()?);
    Ok(())
}
