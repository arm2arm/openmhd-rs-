use super::gravity::{Load, assemble};
use super::step::secant;
use super::*;
use crate::Catalogue;

#[test]
fn common_precursor_epochs_before_the_cold_fold() -> Result<()> {
    for n in [16, 32, 64] {
        for end in [48, 98] {
            for clock in [192, 384] {
                let args = [n, clock, end].map(|x: usize| x.to_string());
                let (side, c, count) = precursor_schedule(&args)?;
                assert_eq!((side, c, count), (n, clock, end * (clock / 192)));
                assert_eq!(epoch(count, clock), epoch(end, 192));
                assert!(epoch(count, clock) < 0.4);
            }
        }
    }
    assert!(epoch(99, 192) > 0.4);
    Ok(())
}

#[test]
fn reject_unregistered_material_extensions() {
    for line in [
        "",
        "16 192",
        "16 192 1",
        "16 384 99",
        "8 192 48",
        "32 768 48",
        "64 1536 98",
        "32 384 48 extra",
        "64 192 0",
    ] {
        let args: Vec<_> = line.split_whitespace().map(str::to_owned).collect();
        assert!(precursor_schedule(&args).is_err(), "{line}");
    }
}

#[test]
fn restricted_clock_and_ordered_layers() -> Result<()> {
    for n in [16, 32, 64] {
        for clock in [192, 384, 768, 1536] {
            assert_eq!(parse(&[n.to_string(), clock.to_string()])?, (n, clock));
            assert_eq!(epoch(clock / 192, clock), epoch(1, 192));
        }
    }
    for args in ["", "8 192", "128 192", "64 0", "16 768 extra", "32 3072"] {
        let args: Vec<_> = args.split_whitespace().map(str::to_owned).collect();
        assert!(parse(&args).is_err());
    }
    let (model, mut state) = initial(16, &mut std::io::sink())?;
    let first = state.x[0];
    state.x[0].gas = state.x[1].gas;
    assert!(model.field(&state.x).is_err());
    state.x[0] = first;
    state.x[0].dm = state.x[15].dm - 1.01;
    assert!(model.field(&state.x).is_err());
    Ok(())
}

#[test]
fn unequal_slabs_differentiate_full_binding() -> Result<()> {
    let (m, mut s) = initial(16, &mut std::io::sink())?;
    s.x[0].gas -= 0.011;
    s.x[5].gas += 0.023;
    s.x[9].dm -= 0.009;
    let field = m.field(&s.x)?;
    assert!(field.net.abs() < 1e-12);
    // Perturb every independent coordinate, including the periodic edge.
    // The deformation changes the binding of each slab to itself as well.
    let delta = 2e-6;
    for i in 0..s.x.len() {
        let force = assemble(&field.loads, i);
        for gas in [true, false] {
            let at = |d: f64| -> Result<f64> {
                let mut x = s.x.clone();
                if gas {
                    x[i].gas += d;
                } else {
                    x[i].dm += d;
                }
                Ok(m.field(&x)?.binding)
            };
            let derivative = (at(delta)? - at(-delta)?) / (2. * delta);
            let f = if gas { force.gas } else { force.dm };
            assert!(
                (derivative + f).abs() < 1e-10,
                "i={i} gas={gas} slope={derivative} force={f}"
            );
        }
    }
    Ok(())
}

#[test]
fn integrated_field_recovers_uniform_width_oracle() -> Result<()> {
    for n in [16, 32, 64] {
        let (m, s) = initial(n, &mut std::io::sink())?;
        let f = m.field(&s.x)?;
        let c = Catalogue {
            n,
            eps: EPS,
            x: s.x
                .iter()
                .map(|x| x.gas + 0.5 / n as f64)
                .chain(s.x.iter().map(|x| x.dm))
                .collect(),
            mass: m
                .mass
                .iter()
                .map(|v| v.gas)
                .chain(m.mass.iter().map(|v| v.dm))
                .collect(),
        };
        let g = m.layer.evaluate(&c.x, &c.mass, true);
        for i in 0..n {
            let load = f.loads[i];
            assert!(((load.left + load.right) / c.mass[i] - g[i]).abs() < 1e-10);
            assert!((load.dm / c.mass[i + n] - g[i + n]).abs() < 1e-10);
            assert!((f.edge[i] - m.layer.sample(&c, s.x[i].gas, false)).abs() < 1e-10);
            assert!((f.phi[i].gas - m.layer.sample(&c, c.x[i], true)).abs() < 1e-10);
            assert!((f.phi[i].dm - m.layer.sample(&c, c.x[n + i], false)).abs() < 1e-10);
        }
    }
    Ok(())
}

#[test]
fn affine_load_power_and_consistent_inertia() -> Result<()> {
    let (mass, h, phi) = (0.32, 0.17, 0.21);
    let (ql, qr) = (-0.7, 1.3);
    let (gl, gr) = (-0.2, 1.1);
    let mean = phi - h * (gl / 2. + (gr - gl) / 6.);
    let end = phi - h * (gl + gr) / 2.;
    let force = Load::gas(mass, h, phi, mean, end);
    let exact = mass * ((ql + qr) * (gl + gr) / 4. + (qr - ql) * (gr - gl) / 12.);
    for boost in [0., 4., -3.] {
        let power = force.left * (ql + boost) + force.right * (qr + boost);
        assert!((power - exact - boost * mass * (gl + gr) / 2.).abs() < 1e-14);
    }
    let variance = kinetic(mass, ql, qr) - 0.5 * mass * (0.5 * (ql + qr)).powi(2);
    assert!((variance - mass * (qr - ql).powi(2) / 24.).abs() < 1e-14);

    let (m, s) = initial(16, &mut std::io::sink())?;
    let mut b = vec![0.; s.q.len()];
    for (i, mass) in m.mass.iter().enumerate() {
        let j = next(i, s.q.len());
        b[i] += mass.gas * (2. * s.q[i].gas + s.q[j].gas) / 6.;
        b[j] += mass.gas * (s.q[i].gas + 2. * s.q[j].gas) / 6.;
    }
    for (v, q) in m.inertia.solve(b).iter().zip(s.q) {
        assert!((v - q.gas).abs() < 1e-14);
    }
    Ok(())
}

#[test]
fn adiabatic_secant_and_short_step() -> Result<()> {
    let (e, h) = (0.03, 0.25);
    for r in [0.7, 1. - 1e-14, 1., 1. + 1e-14, 1.4] {
        let p = secant(e, h, h * r)?;
        let e1 = e - p * (h * r - h);
        assert!((e1 - e * r.powf(1. - GAMMA)).abs() < 1e-15);
        assert!((p - secant(e1, h * r, h)?).abs() < 1e-14);
    }
    assert!(secant(e, h, 0.).is_err());
    assert!(secant(-e, h, h).is_err());
    let mut out = std::io::sink();
    let (m, s) = initial(16, &mut out)?;
    let f = m.field(&s.x)?;
    let (end, field) = m.advance(&s, &f, 1, 192, &mut out)?;
    let t0 = s.totals(&m);
    let t1 = end.totals(&m);
    let du = field.binding - f.binding;
    assert!(du.abs() > 1e-12);
    assert!((t1.momentum - t0.momentum).abs() < 1e-12);
    let de = (t1.internal - t0.internal) + (t1.gas - t0.gas) + (t1.dm - t0.dm);
    assert!((de + (A0 * epoch(1, 192)).sqrt() * du).abs() < 1e-11);
    for i in 0..s.x.len() {
        let r = width(&end.x, i).gas / width(&s.x, i).gas;
        assert!((end.internal[i] / s.internal[i] - r.powf(1. - GAMMA)).abs() < 1e-12);
    }
    Ok(())
}

#[test]
fn registered_stream_endpoints() -> Result<()> {
    for n in [16, 32, 64] {
        for c in [192, 384] {
            for e in [98, 128, 192] {
                let args = [n, c, e].map(|v: usize| v.to_string());
                assert_eq!(stream_schedule(&args)?, (n, c, e * (c / 192)));
                assert_eq!(epoch(e * (c / 192), c), epoch(e, 192));
            }
        }
    }
    for line in [
        "8 192 98",
        "16 768 98",
        "16 192 48",
        "32 384 193",
        "64 192",
        "64 192 98 0",
    ] {
        let args: Vec<_> = line.split_whitespace().map(str::to_string).collect();
        assert!(stream_schedule(&args).is_err());
    }
    Ok(())
}

#[test]
fn coincident_particles_keep_finite_forces_and_gas_order() -> Result<()> {
    let (mut model, mut state) = initial(16, &mut std::io::sink())?;
    state.x[7].dm = state.x[8].dm;
    assert!(model.field(&state.x).is_err());
    model.mode = Mode::Stream;
    let field = model.field(&state.x)?;
    assert_eq!(field.loads[7].dm, field.loads[8].dm);
    assert_eq!(field.phi[7].dm, field.phi[8].dm);
    assert!(field.net.abs() < 1e-12);
    let mut broken = state.x.clone();
    broken[7].gas = broken[8].gas;
    assert!(model.field(&broken).is_err());
    state.x[8].dm = f64::NAN;
    assert!(model.field(&state.x).is_err());
    Ok(())
}

#[test]
fn exchanged_particles_preserve_the_binding_gradient() -> Result<()> {
    let (mut model, mut state) = initial(16, &mut std::io::sink())?;
    let original = model.field(&state.x)?;
    let (l, r) = (7, 9);
    (state.x[l].dm, state.x[r].dm) = (state.x[r].dm, state.x[l].dm);
    assert!(model.field(&state.x).is_err());
    model.mode = Mode::Stream;
    let swapped = model.field(&state.x)?;
    assert!((swapped.binding - original.binding).abs() < 1e-14);
    for (i, j) in [(l, r), (r, l)] {
        assert!((swapped.loads[i].dm - original.loads[j].dm).abs() < 1e-14);
        let sample = |d: f64| -> Result<f64> {
            let mut x = state.x.clone();
            x[i].dm += d;
            Ok(model.field(&x)?.binding)
        };
        let delta = 2e-6;
        let slope = (sample(delta)? - sample(-delta)?) / (2. * delta);
        assert!((slope + swapped.loads[i].dm).abs() <= 1e-10);
    }
    Ok(())
}

#[test]
fn particle_labels_pass_through_the_centre() -> Result<()> {
    let (mut model, mut state) = initial(16, &mut std::io::sink())?;
    model.mode = Mode::Stream;
    state.x[7].dm = 0.5 - 1e-6;
    state.x[9].dm = 0.5 + 1e-6;
    let field = model.field(&state.x)?;
    let (end, close) = model.advance(&state, &field, 1, 192, &mut std::io::sink())?;
    assert!(end.x[7].dm > end.x[8].dm && end.x[8].dm > end.x[9].dm);
    assert!(end.q[7].dm > 0. && end.q[9].dm < 0.);
    let a = state.totals(&model);
    let b = end.totals(&model);
    let change = (b.gas - a.gas) + (b.dm - a.dm) + (b.internal - a.internal);
    assert!((change + (A0 * epoch(1, 192)).sqrt() * (close.binding - field.binding)).abs() < 1e-11);
    Ok(())
}

#[test]
fn expanding_stream_only_heats_compressed_layers() -> Result<()> {
    let (mut model, state) = initial(16, &mut std::io::sink())?;
    model.mode = Mode::Stream;
    let field = model.field(&state.x)?;
    let (end, _) = model.advance(&state, &field, 1, 192, &mut std::io::sink())?;
    let mut count = 0;
    for i in 0..state.x.len() {
        let a = width(&state.x, i).gas;
        let b = width(&end.x, i).gas;
        let excess = end.internal[i] - state.internal[i] * (b / a).powf(1. - GAMMA);
        if b < a {
            assert!(excess > 0.);
            count += 1;
        } else {
            assert!(excess.abs() < 1e-14);
        }
    }
    assert!(count > 0 && count < state.x.len());
    Ok(())
}

#[test]
fn relaxed_stream_has_only_two_paired_releases() -> Result<()> {
    for clock in [192, 384] {
        for end in [128, 192] {
            let args = [64, clock, end].map(|v: usize| v.to_string());
            assert_eq!(relaxed_schedule(&args)?, (64, clock, end * (clock / 192)));
        }
    }
    for line in [
        "16 384 192",
        "32 192 128",
        "64 192 98",
        "64 768 192",
        "64 192 173",
    ] {
        let v: Vec<_> = line.split_whitespace().map(str::to_string).collect();
        assert!(relaxed_schedule(&v).is_err());
    }
    Ok(())
}

#[test]
fn refinement_selects_only_matched_clocks() -> Result<()> {
    for c in [384, 768] {
        for end in [98, 128, 192] {
            for name in ["smooth", "relaxed"] {
                let args = [name.into(), "128".into(), c.to_string(), end.to_string()];
                if name == "smooth" && end != 98 {
                    assert!(refinement_schedule(&args).is_err());
                    continue;
                }
                let (mode, clock, count) = refinement_schedule(&args)?;
                assert!(
                    mode == if name == "smooth" {
                        Mode::Smooth
                    } else {
                        Mode::Relaxed
                    }
                );
                assert_eq!((clock, count), (c, end * (c / 192)));
                assert_eq!(epoch(count, clock), epoch(end, 192));
            }
        }
    }
    Ok(())
}

#[test]
fn refinement_keeps_historical_inventories_closed() {
    for line in [
        "",
        "relaxed 128 384",
        "relaxed 128 384 128 extra",
        "relaxed 64 384 128",
        "stream 128 384 98",
        "smooth 128 192 98",
        "smooth 128 768 99",
        "relaxed 128 1536 192",
        "relaxed 128 384 173",
    ] {
        let args: Vec<_> = line.split_whitespace().map(str::to_string).collect();
        assert!(refinement_schedule(&args).is_err(), "{line}");
    }
    for c in [384, 768] {
        for end in [98, 128, 192] {
            let args = [128, c, end].map(|v: usize| v.to_string());
            assert!(parse(&args[..2]).is_err());
            assert!(precursor_schedule(&args).is_err());
            assert!(stream_schedule(&args).is_err());
            assert!(relaxed_schedule(&args).is_err());
        }
    }
}

#[test]
fn refined_initial_state_subdivides_the_original_mass() -> Result<()> {
    let (coarse, a) = initial(64, &mut std::io::sink())?;
    let (fine, b) = initial(128, &mut std::io::sink())?;
    let k0 = SOUND.powi(2) / (GAMMA * RHO.powf(GAMMA - 1.));
    for i in 0..64 {
        let j = 2 * i;
        assert_eq!(b.x[j].add_scaled(-1., a.x[i]).max_abs(), 0.);
        assert_eq!(b.q[j].add_scaled(-1., a.q[i]).max_abs(), 0.);
        let pair = fine.mass[j].add_scaled(1., fine.mass[j + 1]);
        assert!(pair.add_scaled(-1., coarse.mass[i]).max_abs() < 1e-17);
        for l in [j, j + 1] {
            let h = width(&b.x, l).gas;
            let rho = fine.mass[l].gas / h;
            let pressure = (GAMMA - 1.) * b.internal[l] / h;
            assert!((pressure / (k0 * rho.powf(GAMMA)) - 1.).abs() < 1e-13);
        }
    }
    Ok(())
}

#[test]
fn acceptance_uses_the_full_picard_change() -> Result<()> {
    let candidate = [
        Pair { gas: 6e-13, dm: 0. },
        Pair {
            gas: 2e-13,
            dm: -3e-13,
        },
    ];
    for mode in [Mode::Smooth, Mode::Stream, Mode::Relaxed] {
        let mut trial = [Pair::default(); 2];
        let delta = step::update_trial(mode, &mut trial, &candidate)?;
        assert_eq!(delta, 6e-13);
        assert!(delta > 5e-13);
        assert_eq!(trial[1].dm, candidate[1].dm);
        let factor = if mode == Mode::Relaxed { 0.8 } else { 1. };
        for (u, v) in trial.iter().zip(candidate) {
            assert_eq!(u.gas, factor * v.gas);
        }
    }
    let mut trial = [Pair::default()];
    let closing = [Pair {
        gas: 5e-13,
        dm: -2e-13,
    }];
    assert_eq!(
        step::update_trial(Mode::Relaxed, &mut trial, &closing)?,
        5e-13
    );
    assert_eq!(trial[0].gas, closing[0].gas);
    assert_eq!(trial[0].dm, closing[0].dm);
    Ok(())
}

#[test]
fn particle_residual_and_bad_trial_are_not_hidden() -> Result<()> {
    let mut trial = [Pair::default(), Pair::default()];
    let mut next = [
        Pair { gas: 1., dm: 0. },
        Pair {
            gas: 0.,
            dm: f64::NAN,
        },
    ];
    assert!(step::update_trial(Mode::Relaxed, &mut trial, &next).is_err());
    assert_eq!(trial[0].gas, 0.);
    assert!(step::update_trial(Mode::Relaxed, &mut trial, &next[..1]).is_err());
    next[1].dm = -2.;
    assert_eq!(step::update_trial(Mode::Relaxed, &mut trial, &next)?, 2.);
    assert_eq!(trial[0].gas, 0.8);
    assert_eq!(trial[1].dm, -2.);
    Ok(())
}

#[test]
fn relaxed_first_step_preserves_the_equations() -> Result<()> {
    let (mut model, state) = initial(64, &mut std::io::sink())?;
    let field = model.field(&state.x)?;
    for clock in [192, 384] {
        model.mode = Mode::Stream;
        let (original, _) = model.advance(&state, &field, 1, clock, &mut std::io::sink())?;
        model.mode = Mode::Relaxed;
        let (relaxed, _) = model.advance(&state, &field, 1, clock, &mut std::io::sink())?;
        for i in 0..64 {
            assert!(relaxed.x[i].add_scaled(-1., original.x[i]).max_abs() < 1e-11);
            assert!(relaxed.q[i].add_scaled(-1., original.q[i]).max_abs() < 1e-10);
            assert!((relaxed.internal[i] - original.internal[i]).abs() < 1e-14);
        }
    }
    Ok(())
}

#[test]
fn paired_schedule_and_rejected_extensions() -> Result<()> {
    for clock in [384, 768] {
        for end in [98, 128, 192] {
            let args = [128, clock, end].map(|v: usize| v.to_string());
            assert_eq!(paired::schedule(&args)?, (clock, end * (clock / 192)));
            assert!(stream_schedule(&args).is_err());
            assert!(relaxed_schedule(&args).is_err());
            assert!(refinement_schedule(&args).is_err());
        }
    }
    for line in [
        "",
        "128 384",
        "64 384 192",
        "128 192 98",
        "128 768 99",
        "128 768 192 extra",
    ] {
        let args: Vec<_> = line.split_whitespace().map(str::to_string).collect();
        assert!(paired::schedule(&args).is_err(), "{line}");
    }
    Ok(())
}

#[test]
fn paired_homologous_children_recover_parent() -> Result<()> {
    let (a, b, m, d, e) = (1., 0.875, 2., 0.5, 0.125);
    let parent = step::stress(m, d, e, a, b)?.pressure - secant(e, a, b)?;
    for f in [0.125, 0.5, 0.875] {
        let split = |v| [f * v, (1. - f) * v];
        let extras = paired::allocate(split(m), split(a), split(b), d)?;
        for extra in extras {
            assert!((extra - parent).abs() < 1e-14);
        }
        // Equal dissipative pressures give zero impulse at the middle node.
        assert!((extras[0] - extras[1]).abs() < 1e-14);
    }
    Ok(())
}

#[test]
fn paired_nonuniform_entropy_and_reversal() -> Result<()> {
    let mass = [0.75, 0.25];
    let opening = [0.25, 0.75];
    let drift = 0.25;
    let swap = |v: [f64; 2]| [v[1], v[0]];
    for closing in [[0.21875, 0.625], [0.28125, 0.625]] {
        let extra = paired::allocate(mass, opening, closing, drift)?;
        let reversed = paired::allocate(swap(mass), swap(opening), swap(closing), drift)?;
        assert_eq!(extra, swap(reversed));
        let end = closing[0] + closing[1];
        let coarse = step::stress(1., drift, 1., 1., end)?;
        let expected = 2. * coarse.ratio * coarse.heat / (1. + coarse.ratio);
        let mut weighted = 0.;
        let mut work = 0.;
        for i in 0..2 {
            let (a, b) = (opening[i], closing[i]);
            let p = paired::stress(1., a, b, extra[i])?;
            let e1 = 1. + p.pressure * (a - b);
            let gain = e1 - p.ratio;
            assert_eq!(extra[i] > 0., b < a);
            assert!((gain - 2. * p.ratio * p.heat / (1. + p.ratio)).abs() < 1e-14);
            weighted += (b / mass[i]).powf(GAMMA - 1.) * gain;
            work += gain;
        }
        // The common factor gamma - 1 cancels in the entropy identity.
        assert!((weighted - end.powf(GAMMA - 1.) * expected).abs() < 1e-14);
        assert!((work - expected).abs() > 1e-6);
        let strain = [0, 1].map(|i| (opening[i] - closing[i]).max(0.) / (opening[i] + closing[i]));
        assert!((extra[0] * strain[1] - extra[1] * strain[0]).abs() < 1e-14);
    }
    Ok(())
}

#[test]
fn paired_vanishing_compression_and_invalid_inputs() -> Result<()> {
    let one = [1., 1.];
    for closing in [one, [0.75, 1.25], [0.75, 1.5], [2., 3.]] {
        assert_eq!(paired::allocate(one, one, closing, 1.)?, [0.; 2]);
    }
    // A real compression can disappear on subtracting rounded pair sums.
    let close = [1_f64.next_down(), 1.];
    assert_eq!(close[0] + close[1], 2.);
    let extra = paired::allocate(one, one, close, 1.)?;
    assert!(extra[0] > 0. && extra[1] == 0.);
    // The unscaled products of the two compression lengths underflow.
    let h = 2_f64.powi(-600);
    let small = paired::allocate([h; 2], [h; 2], [0.5 * h; 2], h)?;
    let normal = paired::allocate(one, one, [0.5; 2], 1.)?;
    assert_eq!(small, normal);
    for bad in [0., -1., f64::NAN, f64::INFINITY] {
        assert!(paired::allocate([1., bad], one, one, 1.).is_err());
        assert!(paired::allocate(one, [bad, 1.], one, 1.).is_err());
        assert!(paired::allocate(one, one, [1., bad], 1.).is_err());
        assert!(paired::allocate(one, one, one, bad).is_err());
    }
    assert!(paired::stress(1., 1., 2., 1.).is_err());
    assert!(paired::stress(1., 1., 0.5, -1.).is_err());
    assert!(paired::pressures(&[Pair::default()], &[], &[], 1.).is_err());
    Ok(())
}

#[test]
fn paired_relaxed_trials_and_coupled_step() -> Result<()> {
    for change in [6e-13, 5e-13] {
        let candidate = [Pair {
            gas: change,
            dm: -change,
        }];
        let mut trial = [Pair::default()];
        assert_eq!(
            step::update_trial(Mode::Paired, &mut trial, &candidate)?,
            change
        );
        assert_eq!(trial[0].dm, -change);
        assert_eq!(
            trial[0].gas,
            if change > 5e-13 { 0.8 * change } else { change }
        );
    }
    let mut out = std::io::sink();
    let (mut model, state) = initial(128, &mut out)?;
    let field = model.field(&state.x)?;
    model.mode = Mode::Relaxed;
    let (native, _) = model.advance(&state, &field, 1, 384, &mut out)?;
    model.mode = Mode::Paired;
    let (new, close) = model.advance(&state, &field, 1, 384, &mut out)?;
    // The pressure change must act on the accepted drift as well as on heat.
    assert!(
        new.q
            .iter()
            .zip(native.q)
            .any(|(q, p)| (q.gas - p.gas).abs() > 1e-13)
    );
    let before = state.totals(&model);
    let after = new.totals(&model);
    let change =
        (after.gas - before.gas) + (after.dm - before.dm) + (after.internal - before.internal);
    assert!((change + (A0 * epoch(1, 384)).sqrt() * (close.binding - field.binding)).abs() < 1e-11);
    assert!((after.momentum - before.momentum).abs() < 1e-12);
    let drift = 2. * (A0.sqrt().recip() - epoch(1, 384).sqrt().recip());
    let mut heated = 0;
    for i in (0..128).step_by(2) {
        let mut gain = 0.;
        let (mut a, mut b, mut m) = (0., 0., 0.);
        for j in i..i + 2 {
            let h0 = width(&state.x, j).gas;
            let h1 = width(&new.x, j).gas;
            let mass = model.mass[j].gas;
            let excess = new.internal[j] - state.internal[j] * (h1 / h0).powf(1. - GAMMA);
            assert!(excess >= -1e-14);
            gain += (h1 / mass).powf(GAMMA - 1.) * excess;
            a += h0;
            b += h1;
            m += mass;
        }
        let parent = step::stress(m, drift, 1., a, b)?;
        let target =
            (b / m).powf(GAMMA - 1.) * 2. * parent.ratio * parent.heat / (1. + parent.ratio);
        assert!((gain - target).abs() < 1e-14);
        if gain > 1e-15 {
            heated += 1;
        }
    }
    assert!(heated > 0 && heated < 64);
    Ok(())
}

#[test]
fn strain_schedule_keeps_to_grids_with_references() -> Result<()> {
    let mut accepted = 0;
    for n in [8, 16, 32, 64, 128, 256] {
        for clock in [192, 384, 768, 1536] {
            for end in [48, 98, 128, 192, 256] {
                let args = [n, clock, end].map(|v: usize| v.to_string());
                if let Ok(run) = strain_schedule(&args) {
                    assert_eq!(run, (n, clock, end * (clock / 192)));
                    accepted += 1;
                }
            }
        }
    }
    assert_eq!(accepted, 11);
    for line in ["", "64 384", "64 384 98 extra", "64 384 -98"] {
        let args: Vec<_> = line.split_whitespace().map(str::to_string).collect();
        assert!(strain_schedule(&args).is_err(), "{line}");
    }
    Ok(())
}

#[test]
fn strain_sheet_step_keeps_energy_and_heats_less() -> Result<()> {
    let mut out = std::io::sink();
    let mut previous = f64::INFINITY;
    for n in [64, 128] {
        let (mut model, state) = initial(n, &mut out)?;
        let field = model.field(&state.x)?;
        let before = state.totals(&model);
        let mut heat = [0.; 2];
        for (mode, heat) in [Mode::Relaxed, Mode::Strain].into_iter().zip(&mut heat) {
            model.mode = mode;
            let (new, close) = model.advance(&state, &field, 1, 384, &mut out)?;
            let after = new.totals(&model);
            let change = (after.gas - before.gas)
                + (after.dm - before.dm)
                + (after.internal - before.internal);
            let work = (A0 * epoch(1, 384)).sqrt() * (close.binding - field.binding);
            assert!((change + work).abs() < 1e-11);
            assert!((after.momentum - before.momentum).abs() < 1e-12);
            for i in 0..n {
                let (h0, h1) = (width(&state.x, i).gas, width(&new.x, i).gas);
                let gain = new.internal[i] / state.internal[i] * (h1 / h0).powf(GAMMA - 1.) - 1.;
                assert!(gain > -1e-13);
                assert!(h1 < h0 || gain < 1e-13);
                *heat += state.internal[i] * gain.max(0.);
            }
        }
        // The flow is smooth. The common strain of neighbours carries nearly
        // all of the compression, and the rest falls faster on refinement.
        let ratio = heat[1] / heat[0];
        assert!(
            ratio > 0. && ratio < 0.05 && ratio < 0.5 * previous,
            "{ratio}"
        );
        previous = ratio;
    }
    Ok(())
}

#[test]
fn mixing_cancels_an_alternating_gas_mode() -> Result<()> {
    let mut mixer = step::Mixer::default();
    let mut q = [Pair { gas: 1., dm: 0. }];
    for i in 1..=2 {
        let candidate = [Pair {
            gas: -0.875 * q[0].gas,
            dm: f64::from(i),
        }];
        assert!(mixer.update(&mut q, &candidate)? > 5e-13);
        assert_eq!(q[0].dm, f64::from(i));
    }
    assert!(q[0].gas.abs() < 1e-15);
    let last = [Pair { gas: 4e-13, dm: 2. }];
    assert!(mixer.update(&mut q, &last)? <= 5e-13);
    assert_eq!(q[0].gas, last[0].gas);
    Ok(())
}

#[test]
fn mixing_never_accepts_a_small_damped_update() -> Result<()> {
    let mut mixer = step::Mixer::default();
    let mut q = [Pair::default()];
    for _ in 0..2 {
        let target = [Pair {
            gas: q[0].gas + 6e-13,
            dm: 0.,
        }];
        assert!(mixer.update(&mut q, &target)? > 5e-13);
        assert!(q[0].gas < target[0].gas);
    }
    assert!(
        mixer
            .update(
                &mut q,
                &[Pair {
                    gas: f64::NAN,
                    dm: 0.
                }]
            )
            .is_err()
    );
    Ok(())
}
