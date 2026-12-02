use super::*;
use mhd_vector_pot::moving3::ledger::FaceExposure3;
use moving_mesh::three_d::kinetic::clock::DyadicClock3;

#[test]
fn signed_duration_residual_includes_halfway_and_underflow_cases() {
    for (units, expected) in [(1., 1.), (3., -1.)] {
        let clock = DyadicClock3::new(-0.75, 1. + units * f64::EPSILON, 1.).unwrap();
        let three_quarters = 3 * clock.ticks() / 4;
        assert_eq!(
            clock.step_roundoff(0, three_quarters).unwrap(),
            [expected * 2f64.powi(-54); 2]
        );
        assert_eq!(clock.step_roundoff(1, 2).unwrap(), [0.; 2]);
        assert!(clock.step_roundoff(2, 1).is_err());
    }
    let tiny = f64::from_bits(1);
    for (word, expected) in [((4 << 20) + 1, [-tiny, 0.]), ((4 << 20) - 1, [0., tiny])] {
        let h = f64::from_bits(word);
        let clock = DyadicClock3::new(0., h, h).unwrap();
        assert_eq!(clock.fraction_bits(), 20);
        assert_eq!(clock.step_roundoff(0, 1).unwrap(), expected);
    }
}

#[test]
fn integer_bins_resolve_area_when_absolute_timestamps_round() {
    let sites = sites();
    let velocity = sites.iter().map(|s| (s.id, [0.; 3])).collect();
    let mut base = PeriodicMhd3::new(domain(), &sites, velocity, model(), init).unwrap();
    let start = 2f64.powi(-9);
    base.step(start).unwrap();
    let duration = 2f64.powi(-31) * (1. + 2f64.powi(-16));
    let clock = DyadicClock3::new(start, duration, start).unwrap();
    assert_eq!(clock.fraction_bits(), 20);
    let mut branch = base.event_branch(clock, 8, &[65]).unwrap();
    let step = branch.advance().unwrap().unwrap();
    let (&key, face) = step.ledger.faces().iter().next().unwrap();
    assert_eq!(face.old.area, face.predictor.area);
    let exact_area = (duration / f64::from(clock.ticks())) * face.old.area;
    let bin = step.ledger.exposure_ticks(key, 0, 1).unwrap();
    assert!((bin.physical.area_time - exact_area).abs() <= 4. * f64::EPSILON * exact_area);
    let absolute = step
        .ledger
        .exposure(key, start, clock.stage(1).unwrap().time_arg)
        .unwrap();
    assert!((absolute.area_time - exact_area).abs() > 1e-8 * exact_area);
    assert_eq!(bin.step_roundoff, [0.; 2]);
    assert_eq!(bin.flux_clock_bound, [0.; 8]);
    assert_eq!(bin.area_clock_bound, 0.);
    assert_eq!(base.time(), start);
}

#[test]
fn nested_event_branches_share_physical_bins_and_keep_gcl_separate() {
    let sites = sites();
    let base = PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), init).unwrap();
    let clock = DyadicClock3::new(0., 0.25 * (1. + f64::EPSILON), 1.).unwrap();
    let coarse = base
        .event_branch(clock, 8, &[3073])
        .unwrap()
        .advance()
        .unwrap()
        .unwrap();
    let fine = base
        .event_branch(clock, 9, &[1001, 3073])
        .unwrap()
        .advance()
        .unwrap()
        .unwrap();
    let end = coarse.interval.end.tick;
    let cut = fine.interval.end.tick;
    let share = f64::from(cut) / f64::from(end);
    let mut nonzero_gcl = false;
    for (&key, row) in coarse.ledger.faces() {
        let [a, b] = coarse.ledger.on_finer_event_bin(&fine.ledger, key).unwrap();
        let rest = coarse.ledger.exposure_ticks(key, cut, end).unwrap();
        let full = coarse.ledger.exposure_ticks(key, 0, end).unwrap();
        assert_eq!(
            b.physical,
            fine.ledger
                .exposure(key, 0., fine.interval.end.time_arg)
                .unwrap()
        );
        assert_eq!(b.tag_weighted, b.physical);
        assert_eq!(a.gcl_exchange, row.gcl_exchange.map(|x| share * x));
        assert_eq!(b.gcl_exchange, fine.ledger.faces()[&key].gcl_exchange);
        nonzero_gcl |= a.gcl_exchange.iter().any(|&x| x != 0.);
        assert!(a.step_roundoff[0] != 0. && a.step_roundoff[0] == a.step_roundoff[1]);
        assert!(a.area_clock_bound >= a.step_roundoff[0].abs() * share * row.old.area);
        for k in 0..8 {
            let scale = full.physical.absolute_net[k].max(f64::MIN_POSITIVE);
            assert!(
                (a.physical.signed[k] + rest.physical.signed[k] - full.physical.signed[k]).abs()
                    <= 32. * f64::EPSILON * scale
            );
            assert!(
                (a.physical.absolute_net[k] + rest.physical.absolute_net[k]
                    - full.physical.absolute_net[k])
                    .abs()
                    <= 32. * f64::EPSILON * scale
            );
            assert!(
                a.flux_clock_bound[k] >= a.step_roundoff[0].abs() * share * row.old.rate[k].abs()
            );
        }
    }
    assert!(nonzero_gcl);
}

#[test]
fn tick_bins_reject_unrelated_origins_clocks_and_extents() {
    let s = sites();
    let new = || PeriodicMhd3::new(domain(), &s, flow(&s), model(), init).unwrap();
    let base = new();
    let independent = new();
    let mut smooth = new();
    let clock = DyadicClock3::new(0., 0.25, 1.).unwrap();
    let first = |base: &PeriodicMhd3, clock, level, end| {
        base.event_branch(clock, level, &[end])
            .unwrap()
            .advance()
            .unwrap()
            .unwrap()
            .ledger
    };
    let a = first(&base, clock, 8, 2);
    let longer = first(&base, clock, 9, 3);
    let foreign = first(&independent, clock, 9, 1);
    let other = first(&base, DyadicClock3::new(0., 0.125, 1.).unwrap(), 9, 1);
    let (_, uncharted) = smooth.step_with_face_ledger(1. / 1024.).unwrap();
    let (&actual, _) = a.faces().iter().next().unwrap();
    let FaceKey3::Interior { lo, hi, .. } = actual else {
        panic!("expected periodic face")
    };
    let missing = FaceKey3::Interior {
        lo,
        hi,
        hi_image: Image3([5, -2, 3]),
    };
    assert!(!a.faces().contains_key(&missing));
    assert_eq!(
        a.exposure_ticks(missing, 0, 2).unwrap().physical,
        FaceExposure3::default()
    );
    assert_eq!(
        a.exposure_ticks(actual, 1, 1).unwrap().gcl_exchange,
        [0.; 8]
    );
    assert!(a.exposure_ticks(missing, 0, 3).is_err());
    assert!(a.exposure_ticks(actual, 2, 1).is_err());
    assert!(uncharted.exposure_ticks(actual, 0, 1).is_err());
    for ledger in [&longer, &foreign, &other, &uncharted] {
        assert!(a.on_finer_event_bin(ledger, missing).is_err());
    }
}
