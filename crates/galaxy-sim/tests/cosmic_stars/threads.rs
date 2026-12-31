//! The worker count must not enter the draws or selection of the first failure.
use super::*;

fn experiment(workers: usize, fail: bool) -> (Vec<u8>, Vec<Vec3>) {
    let pool = rayon::ThreadPoolBuilder::new()
        .num_threads(workers)
        .build()
        .unwrap();
    pool.install(|| {
        assert_eq!(mhd_parallel::team_size(), workers);
        let mut run = dense();
        run.enable_stars(StarConfig {
            target_mass: 2e-7 * run.gas.cells[0].mass,
            ..CONFIG
        })
        .unwrap();
        if fail {
            let initial = run.gas.cells.clone();
            for i in [51, 9] {
                run.gas.cells[i].tracers[0] = 0.03 * run.gas.cells[i].mass;
            }
            let checkpoint = run.stellar_checkpoint().unwrap();
            let forces = run.pull().to_vec();
            let error = run.step(END).unwrap_err();
            assert!(
                matches!(error, CosmicError::Source { cell: 9, .. }),
                "{error}"
            );
            assert_eq!(checkpoint, run.stellar_checkpoint().unwrap());
            assert_eq!(forces, run.pull());
            run.gas.cells = initial;
        }
        run.step(END).unwrap();
        assert!((1..COUNT).contains(&run.stars().len()));
        run.step(END + 1e-7).unwrap();
        (run.stellar_checkpoint().unwrap(), run.pull().to_vec())
    })
}

#[test]
fn fractional_births_match_across_teams() {
    assert_eq!(experiment(1, false), experiment(4, false));
}

#[test]
fn first_bad_cell_and_retried_draws_match_across_teams() {
    let expected = experiment(1, false);
    assert_eq!(experiment(1, true), expected);
    assert_eq!(experiment(4, true), expected);
}
