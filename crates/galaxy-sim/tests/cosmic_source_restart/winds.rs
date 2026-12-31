//! Exercise divided wind ownership including ranks with no gas and an active sink.
use super::*;
use galaxy_ism::wind::Wind;
use galaxy_sim::cosmic::GravityClock;
use sha2::{Digest, Sha256};

#[path = "winds/field.rs"]
mod field;

#[path = "winds/ledger.rs"]
mod ledger;

const CLOCK: GravityClock = GravityClock::Particles(1., 8);
const END: f64 = 0.010101;

fn config(loading: f64) -> StarConfig {
    StarConfig {
        wind: Some(Wind::new(0.25, loading).unwrap()),
        ..STARS
    }
}

fn box_on(rank: usize, n: usize) -> Universe {
    let (gas, dark) = driver::dense_box(4).unwrap();
    Universe::divided(
        background(),
        ACCURACY,
        START,
        gas.divide().unwrap(),
        dark[range(rank, n, dark.len())].to_vec(),
        dark.len(),
    )
    .unwrap()
}

fn restore(path: &Path, cfg: StarConfig, clock: GravityClock) -> Result<Universe, CosmicError> {
    Universe::from_divided_checkpoint_with_clock(
        path,
        background(),
        ACCURACY,
        cfg,
        Some(HOLE),
        clock,
    )
}

fn initialize(rank: usize, n: usize) -> Universe {
    let mut run = box_on(rank, n);
    run.enable_divided_stars(config(1e8)).unwrap();
    run.enable_divided_k08(HOLE).unwrap();
    run
}

fn check(left: &[Universe], right: &[Universe]) {
    same(left, right);
    let balances = |parts: &[Universe]| {
        let w = parts[0].sources().unwrap().wind_budget().unwrap();
        let mut per_cell = Vec::new();
        for run in parts {
            let sources = run.sources().unwrap();
            assert_eq!(sources.wind_budget(), Some(w));
            let local = sources.wind_credits_j().unwrap();
            assert_eq!(local.len(), run.gas.own().len());
            per_cell.extend_from_slice(local);
        }
        let pending = per_cell.iter().sum::<f64>();
        assert!((pending - w.pending_j).abs() <= 1e-11 * w.pending_j);
        assert!((w.credited_j - pending - w.launched.spent_j).abs() <= 1e-11 * w.credited_j);
        (w, per_cell)
    };
    assert_eq!(balances(left), balances(right));
}

#[test]
fn stored_reserves_and_active_sink_survive_rank_changes() {
    let dir = Scratch::new("wind-hot");
    let path = dir.0.join("seed");
    let seed = local::run(2, |rank| {
        let mut run = initialize(rank, 2);
        run.step_particle_blocks(HOLE.seed_a, 1., 8).unwrap();
        run.write_divided_checkpoint_with_clock(&path, CLOCK)
            .unwrap();
        run
    });
    let w = seed[0].sources().unwrap().wind_budget().unwrap();
    assert!(w.launched.events > 0 && w.pending_j > 0.);
    assert_eq!(&fs::read(&path).unwrap()[..8], b"C3part03");
    let read = local::run(3, |_| restore(&path, config(1e8), CLOCK).unwrap());
    check(&seed, &read);
    let next = dir.0.join("hot");
    let resumed = local::run(3, |_| {
        let mut run = restore(&path, config(1e8), CLOCK).unwrap();
        run.step_particle_blocks(END, 1., 8).unwrap();
        run.write_divided_checkpoint_with_clock(&next, CLOCK)
            .unwrap();
        run
    });
    assert!(resumed[0].k08().unwrap().total.heat > 0.);
    let direct = local::run(1, |rank| {
        let mut run = initialize(rank, 1);
        run.step_particle_blocks(HOLE.seed_a, 1., 8).unwrap();
        run.step_particle_blocks(END, 1., 8).unwrap();
        run
    });
    check(&resumed, &direct);
    let one = local::run(1, |_| restore(&next, config(1e8), CLOCK).unwrap());
    check(&resumed, &one);
}

#[test]
fn inconsistent_setup_clock_and_reservoir_reject_collectively() {
    let dir = Scratch::new("wind-config");
    let file = dir.0.join("live");
    let attempts = local::run(3, |rank| {
        let mut run = box_on(rank, 3);
        let mut bad = run
            .enable_divided_stars(if rank == 1 { STARS } else { config(2.) })
            .is_err();
        bad &= run
            .enable_divided_stars(config(if rank == 2 { 1e8 } else { 2. }))
            .is_err();
        bad &= run.sources().is_none();
        run.enable_divided_stars(config(2.)).unwrap();
        run.enable_divided_k08(HOLE).unwrap();
        run.write_divided_checkpoint_with_clock(&file, CLOCK)
            .unwrap();
        let old = fs::read(&file).unwrap();
        bad &= restore(&file, config(if rank == 0 { 1e8 } else { 2. }), CLOCK).is_err();
        bad &= restore(&file, STARS, CLOCK).is_err();
        bad &= restore(&file, config(2.), GravityClock::Dark(1., 8)).is_err();
        bad &= restore(&file, config(2.), GravityClock::Shared).is_err();
        bad &= restore(&file, config(2.), CLOCK).is_ok();
        bad && old == fs::read(&file).unwrap()
    });
    assert_eq!(attempts, vec![true; 3]);
}

#[test]
fn damaged_or_inconsistent_wind_page_cannot_be_restored() {
    let dir = Scratch::new("wind-corrupt");
    let path = dir.0.join("seed");
    local::run(2, |rank| {
        let mut run = initialize(rank, 2);
        run.step(HOLE.seed_a).unwrap();
        run.write_divided_checkpoint(&path, None).unwrap();
    });
    let data = fs::read(&path).unwrap();
    let first = 2048;
    let last = first + 64 * 15 * 8;
    let offset = first + 14 * 8;
    for (value, rehash) in [(0., false), (-1., true), (f64::NAN, true), (1e80, true)] {
        let mut damaged = data.clone();
        damaged[offset..offset + 8].copy_from_slice(&value.to_le_bytes());
        if rehash {
            let hash = Sha256::new()
                .chain_update(&damaged[2016..first])
                .chain_update((first as u64).to_le_bytes())
                .chain_update(&damaged[first..last])
                .finalize();
            damaged[last..last + 32].copy_from_slice(&hash);
        }
        fs::write(&path, &damaged).unwrap();
        assert_eq!(
            local::run(3, |_| restore(&path, config(1e8), GravityClock::Shared)
                .is_err()),
            vec![true; 3]
        );
    }
    fs::write(&path, &data).unwrap();
    assert_eq!(
        local::run(3, |_| restore(&path, config(1e8), GravityClock::Shared)
            .is_ok()),
        vec![true; 3]
    );
}

#[test]
fn rejected_step_preserves_credits_and_dark_block_retry() {
    let dir = Scratch::new("wind-rollback");
    let path = dir.0.join("live");
    let retry = local::run(2, |rank| {
        let mut run = initialize(rank, 2);
        run.step_dark_blocks(HOLE.seed_a, 1., 8).unwrap();
        run.write_divided_checkpoint(&path, BLOCKS).unwrap();
        let before = fs::read(&path).unwrap();
        assert!(run.step_dark_blocks(END, 1e-40, 0).is_err());
        run.write_divided_checkpoint(&path, BLOCKS).unwrap();
        assert_eq!(before, fs::read(&path).unwrap());
        run.step_dark_blocks(END, 1., 8).unwrap();
        run
    });
    let clean = local::run(3, |_| {
        let mut run = restore(&path, config(1e8), GravityClock::Dark(1., 8)).unwrap();
        run.step_dark_blocks(END, 1., 8).unwrap();
        run
    });
    check(&retry, &clean);
}
