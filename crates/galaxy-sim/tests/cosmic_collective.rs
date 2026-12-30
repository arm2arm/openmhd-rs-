//! A bad control on one peer must reject before any rank enters a different
//! gas, gravity or clock kernel. Use the existing small dense source fixture.
use cosmology::FlatLambdaCdm;
use galaxy_sim::cosmic::{Accuracy, CosmicError, K08Config, StarConfig, Universe};
use mhd_parallel::peers::{local, range};

#[path = "../examples/cosmic-box.rs"]
#[allow(dead_code)]
mod driver;

const START: f64 = 0.01;
const END: f64 = 0.010_000_1;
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

fn divided(rank: usize, accuracy: Accuracy) -> Result<Universe, CosmicError> {
    let (gas, dark) = driver::dense_box(4).unwrap();
    let background = FlatLambdaCdm::new(100., 0.308, 43.018_708_368_144_7).unwrap();
    let mine = range(rank, 2, dark.len());
    Universe::divided(
        background,
        accuracy,
        START,
        gas.divide()?,
        dark[mine].to_vec(),
        dark.len(),
    )
}

#[test]
fn construction_rejects_different_gravity_mesh_sizes() {
    local::run(2, |rank| {
        let mut settings = ACCURACY;
        if rank == 1 {
            settings.mesh = 0;
        }
        assert!(matches!(
            divided(rank, settings),
            Err(CosmicError::Setup(_))
        ));
    });
}

fn reject(run: &mut Universe, rank: usize) {
    let before = (run.a, run.steps, run.repeated, run.released);
    let pull = run.pull().to_vec();
    let gas = run.gas.cells.clone();
    let dark = run.dark.clone();
    let stars = run.stars().to_vec();
    let hole = run.k08().cloned();
    let end = run.a + 1e-7;
    for field in 0..8 {
        if rank == 1 {
            let s = &mut run.accuracy;
            match field {
                0 => s.mesh = 0,
                1 => s.softening *= 2.,
                2 => s.opening = 0.,
                3 => s.longest *= 0.5,
                4 => s.fall *= 2.,
                5 => s.courant *= 0.5,
                6 => s.gas_steps += 1,
                _ => s.cool = 0.,
            }
        }
        assert!(matches!(run.step(end), Err(CosmicError::Setup(_))));
        assert!(matches!(
            run.step_dark_blocks(end, 1., 0),
            Err(CosmicError::Setup(_))
        ));
        run.accuracy = ACCURACY;
    }
    let different = if rank == 0 {
        run.step(end)
    } else {
        run.step_dark_blocks(end, 1., 0).map(|_| ())
    };
    assert!(matches!(different, Err(CosmicError::Setup(_))));
    assert_eq!((run.a, run.steps, run.repeated, run.released), before);
    assert_eq!(run.gas.cells, gas);
    assert_eq!(run.dark, dark);
    assert_eq!(run.pull(), pull);
    assert_eq!(run.stars(), stars);
    assert_eq!(run.k08(), hole.as_ref());
}

#[test]
fn common_retry_after_ordinary_and_block_clock_mismatches() {
    local::run(2, |rank| {
        let mut run = divided(rank, ACCURACY).unwrap();
        reject(&mut run, rank);
        run.enable_divided_stars(StarConfig {
            h: 0.678,
            target_mass: 1e-12,
            seed: [17; 32],
            wind: None,
        })
        .unwrap();
        reject(&mut run, rank);
        run.enable_divided_k08(K08Config {
            seed_a: END,
            anchor: 0,
            radius_kpc_h: 1.0,
        })
        .unwrap();
        reject(&mut run, rank);
        run.step(END).unwrap();
        assert_eq!(run.a, END);
        assert!(run.black_hole().is_some() && run.sources().unwrap().star_count() > 0);
        reject(&mut run, rank);
        run.step_dark_blocks(END + 1e-7, 1., 0).unwrap();
        assert_eq!(run.a, END + 1e-7);
        assert_eq!(run.steps, 2);
    });
}
