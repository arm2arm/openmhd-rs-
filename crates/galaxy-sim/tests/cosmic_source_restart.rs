//! Rank changes and failed collective I/O on the existing dense thermal box.
use cosmology::FlatLambdaCdm;
use galaxy_sim::cosmic::{Accuracy, CosmicError, K08Config, StarConfig, Universe};
use mhd_parallel::peers::{local, range};
use std::fs;
use std::path::{Path, PathBuf};

#[path = "../examples/cosmic-box.rs"]
#[allow(dead_code)]
mod driver;

const START: f64 = 0.01;
const ACCURACY: Accuracy = Accuracy {
    mesh: 32,
    softening: 0.5,
    opening: 0.3,
    longest: 0.02,
    fall: 0.01,
    courant: 0.3,
    gas_steps: 4,
    cool: 100.0,
};
const STARS: StarConfig = StarConfig {
    h: 0.678,
    target_mass: 1e-12,
    seed: [17; 32],
    wind: None,
};
const HOLE: K08Config = K08Config {
    seed_a: 0.0101,
    anchor: 0,
    radius_kpc_h: 245.0,
};
const BLOCKS: Option<(f64, u8)> = Some((1., 8));

struct Scratch(PathBuf);
impl Scratch {
    fn new(label: &str) -> Self {
        let path = std::env::temp_dir().join(format!("openmhd-{}-{label}", std::process::id()));
        fs::create_dir(&path).unwrap();
        Self(path)
    }
}
impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn background() -> FlatLambdaCdm {
    FlatLambdaCdm::new(100., 0.308, 43.018_708_368_144_7).unwrap()
}

fn initial(rank: usize, n: usize, bh: Option<K08Config>) -> Universe {
    let (gas, dark) = driver::dense_box(4).unwrap();
    let mut run = Universe::divided(
        background(),
        ACCURACY,
        START,
        gas.divide().unwrap(),
        dark[range(rank, n, dark.len())].to_vec(),
        dark.len(),
    )
    .unwrap();
    run.enable_divided_stars(STARS).unwrap();
    if let Some(model) = bh {
        run.enable_divided_k08(model).unwrap();
    }
    run
}

fn read(
    path: &Path,
    bh: Option<K08Config>,
    clock: Option<(f64, u8)>,
) -> Result<Universe, CosmicError> {
    Universe::from_divided_checkpoint(path, background(), ACCURACY, STARS, bh, clock)
}

fn advance(run: &mut Universe, a: f64) {
    if run.k08().is_some() {
        run.step_dark_blocks(a, 1., 8).unwrap();
    } else {
        run.step(a).unwrap();
    }
    assert_eq!(run.a, a);
}

#[test]
fn stellar_samples_refuse_placeholder_fields() {
    local::run(2, |rank| {
        let run = initial(rank, 2, None);
        assert!(driver::Seen::check_sample(&run, 0).is_ok());
        assert!(driver::Seen::check_sample(&run, 1).is_err());
    });
}

#[test]
fn timed_endpoint_saves_gas_and_field() {
    let dir = Scratch::new("timed-field");
    let args = [
        "stars-zero-uv",
        "--dense",
        "4",
        "0.0100002",
        "0",
        dir.0.to_str().unwrap(),
        "0.678",
        "1e-12",
        "17",
        "--magnetic-seed",
        "1e-12",
        "--source-stops",
        "0.0100001,0.0100002",
    ]
    .map(str::to_owned);
    // Both invocations exhaust their budget on the first accepted step.
    // Only the second reaches the output epoch.
    let restart = dir.0.join("restart.bin");
    let gas = dir.0.join("a-0.0100002.bin");
    let field = dir.0.join("b-0.0100002.bin");
    local::run(2, |_| driver::run(&args).unwrap());
    assert!(restart.is_file() && !gas.exists() && !field.exists());
    local::run(3, |_| driver::run(&args).unwrap());
    assert_eq!(fs::read(gas).unwrap(), fs::read(restart).unwrap());
    let bytes = fs::read(field).unwrap();
    assert_eq!(bytes.len(), 64 * 3 * 8);
    assert!(bytes.iter().any(|&v| v != 0));
    let history = fs::read_to_string(dir.0.join("history.tsv")).unwrap();
    assert_eq!(history.lines().count(), 3);
    assert!(history.lines().all(|row| row.split('\t').count() == 26));
}

#[test]
fn rejected_owner_keeps_the_collective_source_step_atomic() {
    local::run(2, |rank| {
        let mut run = initial(rank, 2, None);
        if rank == 1 {
            let i = run.gas.own().last().unwrap();
            assert_eq!(run.gas.name(i), 63);
            let q = &mut run.gas.cells[i];
            q.tracers[0] = 0.03 * q.mass;
        }
        let gas = run.gas.cells.clone();
        let dark = run.dark.clone();
        let err = run.step(START + 1e-7).unwrap_err();
        if rank == 1 {
            assert!(matches!(err, CosmicError::Source { cell: 63, .. }), "{err}");
        } else {
            assert!(matches!(
                err,
                CosmicError::Setup("another rank rejected a stellar source")
            ));
        }
        assert_eq!((run.a, run.steps), (START, 0));
        assert_eq!(run.gas.cells, gas);
        assert_eq!(run.dark, dark);
        assert_eq!(run.sources().unwrap().total.seconds, 0.);
        assert!(run.stars().is_empty());
    });
}

// Keep only the tiny test reference here. Neither file operation assembles
// a catalogue. Include the gravity rows in all four species comparisons.
fn same(a: &[Universe], b: &[Universe]) {
    let gather = |runs: &[Universe]| {
        let mut gas = Vec::new();
        let mut dark = Vec::new();
        let mut stars = Vec::new();
        let mut sink = None;
        for (r, run) in runs.iter().enumerate() {
            let sources = run.sources().unwrap();
            let mut pulls = run.pull().iter().copied();
            for (j, i) in run.gas.own().enumerate() {
                assert_eq!(run.gas.name(i), gas.len());
                gas.push((
                    run.gas.sites[i],
                    run.gas.cells[i],
                    run.gas.mesh.shapes[i].volume,
                    sources.expected_by_cell[j],
                    pulls.next().unwrap(),
                ));
            }
            for p in &run.dark {
                dark.push((*p, pulls.next().unwrap()));
            }
            for (j, p) in run.stars().iter().enumerate() {
                assert_eq!(p.id.entity().counter() as usize, 128 + r + runs.len() * j);
                stars.push((*p, pulls.next().unwrap()));
            }
            if run.black_hole().is_some() {
                let force = pulls.next().unwrap();
                if let Some(previous) = sink {
                    assert_eq!(previous, force);
                }
                sink = Some(force);
            }
            assert!(pulls.next().is_none());
            assert_eq!(run.k08(), runs[0].k08());
            assert_eq!(sources.total, runs[0].sources().unwrap().total);
            assert_eq!(sources.last, runs[0].sources().unwrap().last);
        }
        stars.sort_by_key(|(p, _)| p.id.entity().counter());
        assert_eq!(stars.len(), runs[0].sources().unwrap().star_count());
        assert_eq!((gas.len(), dark.len()), (64, 64));
        (gas, dark, stars, sink)
    };
    assert_eq!(gather(a), gather(b));
    let (u, v) = (&a[0], &b[0]);
    assert_eq!(
        (u.steps, u.repeated, u.a, u.released),
        (v.steps, v.repeated, v.a, v.released)
    );
    assert_eq!(u.k08(), v.k08());
    let (s, t) = (u.sources().unwrap(), v.sources().unwrap());
    assert_eq!(
        (s.config, s.start_a, s.last, s.total),
        (t.config, t.start_a, t.last, t.total)
    );
}

fn exercise(dir: &Path, bh: Option<K08Config>) {
    let clock = bh.and(BLOCKS);
    let start = dir.join("start");
    let step = dir.join("step");
    let end = dir.join("end");
    let initial_parts = local::run(2, |rank| {
        let u = initial(rank, 2, bh);
        u.write_divided_checkpoint(&start, clock).unwrap();
        u
    });
    let restored = local::run(3, |_| read(&start, bh, clock).unwrap());
    same(&initial_parts, &restored);
    let first = local::run(3, |_| {
        let mut u = read(&start, bh, clock).unwrap();
        advance(&mut u, HOLE.seed_a);
        u.write_divided_checkpoint(&step, clock).unwrap();
        u
    });
    assert!(first[0].sources().unwrap().star_count() > 0);
    if bh.is_some() {
        assert_eq!(
            first[0].black_hole().unwrap().active_since,
            Some(HOLE.seed_a)
        );
    }
    let reloaded = local::run(2, |_| read(&step, bh, clock).unwrap());
    same(&first, &reloaded);
    let target = HOLE.seed_a + 1e-6;
    let direct = local::run(2, |rank| {
        let mut u = initial(rank, 2, bh);
        advance(&mut u, HOLE.seed_a);
        advance(&mut u, target);
        u
    });
    let restarted = local::run(2, |_| {
        let mut u = read(&step, bh, clock).unwrap();
        advance(&mut u, target);
        u.write_divided_checkpoint(&end, clock).unwrap();
        u
    });
    same(&direct, &restarted);
    let one = local::run(1, |_| read(&end, bh, clock).unwrap());
    same(&direct, &one);
    if let Some(m) = one[0].k08() {
        assert!(m.total.accreted > 0. && m.total.heat > 0.);
    }
}

#[test]
fn g3_direct_and_two_three_two_one_owners_match() {
    exercise(&Scratch::new("g3").0, None);
}

#[test]
fn k08_activation_force_and_heat_survive_new_owners() {
    exercise(&Scratch::new("k08").0, Some(HOLE));
}

#[test]
fn failed_write_keeps_previous_checkpoint_and_refuses_private_settings() {
    let dir = Scratch::new("save");
    let path = dir.0.join("live");
    let write = |rank| {
        let mut run = initial(rank, 2, Some(HOLE));
        run.write_divided_checkpoint(&path, BLOCKS).unwrap();
        let old = fs::read(&path).unwrap();
        let expected = if rank == 0 { BLOCKS } else { None };
        let mismatch = run.write_divided_checkpoint(&path, expected).is_err();
        let other = dir.0.join("other");
        let paths = run
            .write_divided_checkpoint(if rank == 0 { &other } else { &path }, BLOCKS)
            .is_err();
        if rank == 1 {
            run.dark[0].mass = -1.;
        }
        let bad = run.write_divided_checkpoint(&path, BLOCKS).is_err();
        let same = fs::read(&path).unwrap() == old;
        let reopened = read(&path, Some(HOLE), BLOCKS).is_ok();
        mismatch && paths && bad && same && reopened
    };
    assert!(local::run(2, write).into_iter().all(|ok| ok));
    assert!(!dir.0.join("live.part").exists());
    assert!(!dir.0.join("other").exists());
    fs::write(dir.0.join("live.part"), b"busy").unwrap();
    assert!(
        local::run(2, |rank| initial(rank, 2, Some(HOLE))
            .write_divided_checkpoint(&path, BLOCKS)
            .is_err())
        .into_iter()
        .all(|ok| ok)
    );
    assert_eq!(fs::read(dir.0.join("live.part")).unwrap(), b"busy");
}

#[test]
fn one_reader_mismatch_and_damaged_records_are_collective() {
    let dir = Scratch::new("read");
    let path = dir.0.join("live");
    local::run(2, |rank| {
        let mut u = initial(rank, 2, Some(HOLE));
        advance(&mut u, HOLE.seed_a);
        u.write_divided_checkpoint(&path, BLOCKS).unwrap();
    });
    let data = fs::read(&path).unwrap();
    for index in [
        0,
        2048,
        2048 + 64 * 14 * 8 + 32,
        data.len() - 33,
        data.len() - 1,
    ] {
        let mut invalid = data.clone();
        invalid[index] ^= 1;
        fs::write(&path, invalid).unwrap();
        assert!(
            local::run(2, |_| read(&path, Some(HOLE), BLOCKS).is_err())
                .into_iter()
                .all(|ok| ok)
        );
    }
    for n in [0, 2047, data.len() - 1] {
        fs::write(&path, &data[..n]).unwrap();
        assert!(
            local::run(2, |_| read(&path, Some(HOLE), BLOCKS).is_err())
                .into_iter()
                .all(|ok| ok)
        );
    }
    fs::write(&path, &data).unwrap();
    let results = local::run(2, |rank| {
        let mut rejected = Vec::new();
        for field in 0..5 {
            let (mut accuracy, mut config, mut bh, mut clock) =
                (ACCURACY, STARS, Some(HOLE), BLOCKS);
            if rank == 1 {
                match field {
                    0 => config.seed[0] ^= 1,
                    1 => accuracy.softening *= 2.,
                    2 => bh.as_mut().unwrap().anchor += 1,
                    3 => clock = Some((1., 7)),
                    _ => bh = None,
                }
            }
            rejected.push(
                Universe::from_divided_checkpoint(&path, background(), accuracy, config, bh, clock)
                    .is_err(),
            );
        }
        rejected.push(read(&path, Some(HOLE), BLOCKS).is_ok());
        rejected
    });
    assert_eq!(results, vec![vec![true; 6]; 2]);
    assert_eq!(fs::read(&path).unwrap(), data);
}

#[path = "cosmic_source_restart/particles.rs"]
mod particles;

#[path = "cosmic_source_restart/winds.rs"]
mod winds;
