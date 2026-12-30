use super::*;

const WAVE: Case = Case::Warm {
    magnetic: true,
    side: 8,
    steps: 32,
};

fn mesh(grid: Grid) -> Result<ParticleMesh> {
    Ok(
        ParticleMesh::gaussian_split_tsc(WAVE.pm(), 1., grid.softening())?
            .with_octree(0., Multipole::Quadrupole)?,
    )
}

#[test]
fn volume_settings() -> Result<()> {
    for (flag, grid, point) in [
        ("--fixed-volume", Grid::FixedVolume, Grid::FixedProduct),
        ("--planes-volume", Grid::PlanesVolume, Grid::PlanesProduct),
        (
            "--fixed-volume-e32",
            Grid::FixedVolumeE32,
            Grid::FixedProductE32,
        ),
        (
            "--planes-volume-e32",
            Grid::PlanesVolumeE32,
            Grid::PlanesProductE32,
        ),
    ] {
        let args = [flag, "warm-guide", "8", "32"].map(str::to_owned);
        assert_eq!(Grid::parse(&args)?, (grid, WAVE));
        assert!(grid.volume() && !point.volume());
        assert_eq!(grid.softening(), point.softening());
        assert_eq!(grid.moving(), point.moving());
        assert_eq!(grid.face(), point.face());
        assert_ne!(grid.header(WAVE), point.header(WAVE));
        let state = State::initial(WAVE, grid)?;
        let old = State::initial(WAVE, point)?;
        assert_eq!(state.catalogue()?, old.catalogue()?);
        assert!(State::restore(WAVE, point, &state.checkpoint()?).is_err());
    }
    Ok(())
}

#[test]
fn volume_reject_nonplanar() -> Result<()> {
    let mut state = State::initial(WAVE, Grid::PlanesVolume)?;
    geometry(&state)?;
    for axis in 0..3 {
        let p = state.dm[17];
        let mut x = p.position();
        x[axis] += 1e-6;
        state.dm[17] = Point::from_canonical_momentum(p.id(), p.mass(), x, p.canonical_momentum())?;
        assert!(geometry(&state).is_err());
        state.dm[17] = p;
    }
    Ok(())
}

#[test]
fn volume_dark_pair_split() -> Result<()> {
    let grid = Grid::FixedVolume;
    let state = State::initial(WAVE, grid)?;
    let pm = mesh(grid)?;
    let live = state.field(&pm)?;
    let dark = State::point_field(&state.dm, &pm)?;
    let data = live.volume.as_ref().unwrap();
    assert_eq!(data.sums[2], dark.tree);
    assert_eq!(live.mesh_pair, dark.mesh_pair);
    let points = state.catalogue()?;
    let total: f64 = points
        .iter()
        .zip(&live.potential)
        .map(|(p, phi)| 0.5 * p.mass() * phi)
        .sum();
    assert!((total - live.mesh_pair - live.tree).abs() < 1e-12);
    for d in 0..3 {
        let net: f64 = points
            .iter()
            .zip(&live.acceleration)
            .map(|(p, g)| p.mass() * g[d])
            .sum();
        assert!(net.abs() < 1e-12);
    }
    Ok(())
}

#[test]
fn volume_resume_motion() -> Result<()> {
    let grid = Grid::PlanesVolume;
    let pm = mesh(grid)?;
    let mut state = State::initial(WAVE, grid)?;
    let first = state.field(&pm)?;
    let (second, report) = state.advance(&pm, &first)?;
    assert!(report[19] > 1e-10 && report[17] < 1e-12);
    let bytes = state.checkpoint()?;
    for other in [
        Grid::FixedVolume,
        Grid::PlanesVolumeE32,
        Grid::PlanesProduct,
    ] {
        assert!(State::restore(WAVE, other, &bytes).is_err());
    }
    let mut copy = State::restore(WAVE, grid, &bytes)?;
    let rebuilt = copy.field(&pm)?;
    let (x, a) = state.advance(&pm, &second)?;
    let (y, b) = copy.advance(&pm, &rebuilt)?;
    assert_eq!(a.map(f64::to_bits), b.map(f64::to_bits));
    assert_eq!(x.acceleration, y.acceleration);
    assert_eq!(x.potential, y.potential);
    assert_eq!(x.volume.unwrap().rows, y.volume.unwrap().rows);
    assert!(state.checkpoint()? == copy.checkpoint()?);
    Ok(())
}

#[test]
fn volume_uniform_step() -> Result<()> {
    for grid in [Grid::FixedVolume, Grid::PlanesVolumeE32] {
        let pm = mesh(grid)?;
        let mut state = State::initial(Case::Guide, grid)?;
        let initial = state.field(&pm)?;
        let (next, report) = state.advance(&pm, &initial)?;
        assert!(report[11] < 1e-12 && report[13] < 1e-12);
        for f in [initial, next] {
            assert!(f.acceleration.iter().flatten().all(|v| v.abs() < 1e-10));
        }
    }
    Ok(())
}
