//! Artificial metal dependence for testing composition updates in expanding gas.
//! This has no physical metal ion model. The first step starts at Z = 0.
use super::{CONFIG, COUNT, CosmicError, END, START, Universe, close, dense, dense_inputs};
use galaxy_ism::{
    cooling::Primordial,
    cooling_table::{Axes, CoolingTable, Provenance, Sample},
    photo::PhotoRates,
};
use galaxy_sim::cosmic::{Background, GravityClock, ThermalHistory};
use mhd_parallel::peers::{local, range};
use std::fs;

const NEXT: f64 = 0.010_000_2;

fn table(maximum: Option<f64>) -> ThermalHistory {
    let mut axes = Axes {
        densities: (-26..=-18).map(|i| 10_f64.powi(i)).collect(),
        temperatures: (-8..=36).map(|i| 10_f64.powf(f64::from(i) / 4.)).collect(),
        redshifts: vec![98., 99.],
        metallicities: vec![0.],
    };
    let Some(maximum) = maximum else {
        return ThermalHistory::primordial(Background::zero(), axes).unwrap();
    };
    if maximum > 0. {
        axes.metallicities.push(maximum);
    }
    let mut samples = Vec::new();
    for &z in &axes.redshifts {
        let model = Primordial::new(PhotoRates::ZERO, z)
            .unwrap()
            .with_cold_gas()
            .with_hot_gas();
        for &metals in &axes.metallicities {
            for &rho in &axes.densities {
                for &t in &axes.temperatures {
                    let s = model.evaluate(rho, t).unwrap();
                    samples.push(Sample {
                        energy: s.energy,
                        electrons: s.species.electrons * 1e6,
                        cooling: s.channels.iter().sum::<f64>() * (1. + 100. * metals),
                        heating: s.photoheating,
                    });
                }
            }
        }
    }
    let provenance = Provenance {
        model: "Manufactured H/He emission times (1 + 100 Z)".into(),
        version: "v1".into(),
        usage: "Integration test only".into(),
        composition: "H/He charge and energy, artificial emission".into(),
        uv_identity: [0; 32],
    };
    let grid = CoolingTable::new(axes, samples, provenance).unwrap();
    ThermalHistory::tabulated(Background::zero(), grid).unwrap()
}

fn serial(history: ThermalHistory) -> Universe {
    let mut run = dense();
    for q in &mut run.gas.cells {
        q.tracers[0] = 0.;
    }
    run.enable_stars_with_radiation(CONFIG, history).unwrap();
    run
}

fn divided(rank: usize, size: usize, history: ThermalHistory) -> Universe {
    let (bg, ac, mut gas, dark) = dense_inputs();
    for q in &mut gas.cells {
        q.tracers[0] = 0.;
    }
    let mut state = Universe::divided(
        bg,
        ac,
        START,
        gas.divide().unwrap(),
        dark[range(rank, size, COUNT)].to_vec(),
        COUNT,
    )
    .unwrap();
    state
        .enable_divided_stars_with_radiation(CONFIG, history)
        .unwrap();
    state
}

#[test]
fn newly_formed_metals_cannot_leave_the_table() {
    // All opening lookups are valid. Only fresh yields exceed this grid.
    let mut run = serial(table(Some(0.)));
    let before = run.stellar_checkpoint().unwrap();
    let error = run.step(END).unwrap_err();
    assert!(matches!(error, CosmicError::Source { .. }));
    assert_eq!(before, run.stellar_checkpoint().unwrap());

    // A strict positive upper bound should also reject excessive returns.
    let limited = table(Some(1e-14));
    let intact = local::run(3, |rank| {
        let mut state = divided(rank, 3, limited.clone());
        let gas = state.gas.cells.clone();
        let dark = state.dark.clone();
        let forces = state.pull().to_vec();
        let error = state.step(END).is_err();
        error
            && state.a == START
            && state.steps == 0
            && state.gas.cells == gas
            && state.dark == dark
            && state.pull() == forces
            && state.stars().is_empty()
            && state.sources().unwrap().total.seconds == 0.
    });
    assert_eq!(intact, [true; 3]);
}

#[test]
fn gas_rebinds_after_enrichment_on_a_new_partition() {
    let history = table(Some(0.02));
    let mut run = serial(history.clone());
    let mut passive = serial(table(None));
    let mass: f64 = run.gas.cells.iter().map(|q| q.mass).sum();
    let mut scaled = 0.;
    for end in [END, NEXT] {
        passive.step(end).unwrap();
        run.step(end).unwrap();
        assert_eq!(run.a, end);
        let budget = run.sources().unwrap().total;
        let last = run.sources().unwrap().last;
        let control = passive.sources().unwrap().last;
        if end == END {
            assert_eq!(last, control);
        } else {
            assert!(last.cooled > control.cooled);
            println!(
                "ENRICHED cooled={:.16e} passive={:.16e} produced={:.16e}",
                last.cooled, control.cooled, budget.new_metals
            );
        }
        scaled += end * end * (last.supernovae + last.heated - last.cooled - last.stellar_thermal);
        close(budget.scaled_thermal, scaled, 1e-12);
        let gas: f64 = run.gas.cells.iter().map(|q| q.mass).sum();
        let metals: f64 = run.gas.cells.iter().map(|q| q.tracers[0]).sum();
        assert!(budget.new_metals > 0. && budget.returned > 0.);
        close(gas + budget.drawn, mass, 1e-12);
        close(metals + budget.stellar_metals, budget.new_metals, 1e-11);
    }

    let dir = std::env::temp_dir().join(format!("openmhd-enrich-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    let path = dir.join("source.bin");
    let written = local::run(2, |rank| {
        let mut state = divided(rank, 2, history.clone());
        state.step(END).unwrap();
        state.write_divided_checkpoint(&path, None).unwrap();
        state.step(NEXT).unwrap();
        state.sources().unwrap().total
    });
    let restored = local::run(3, |_| {
        let mut state = Universe::from_divided_checkpoint_with_radiation(
            &path,
            run.background,
            run.accuracy,
            CONFIG,
            None,
            GravityClock::Shared,
            history.clone(),
        )
        .unwrap();
        state.step(NEXT).unwrap();
        state.sources().unwrap().total
    });
    fs::remove_dir_all(dir).unwrap();
    assert_eq!(written, [written[0]; 2]);
    assert_eq!(restored, [written[0]; 3]);
}
