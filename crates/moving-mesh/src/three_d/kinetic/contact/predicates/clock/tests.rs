use super::*;

fn arch(center: D, radius_squared: D, quartic: bool) -> KineticPredicate3 {
    let shift = Polynomial::new(vec![center.neg(), D::one()]);
    let mut p = Polynomial::new(vec![radius_squared])
        .add(&shift.mul(&shift).unwrap().neg())
        .unwrap();
    if quartic {
        p = p
            .mul(&Polynomial::new(vec![D::one(), D::zero(), D::one()]))
            .unwrap();
    }
    KineticPredicate3(p)
}

#[test]
fn grid_limit_tracks_the_macrostep_start_and_unit_scale() {
    let c = DyadicClock3::new(-2.0f64.powi(35), 1., 1.).unwrap();
    assert_eq!(c.fraction_bits(), 10);
    assert_eq!(c.interval(0, 1).unwrap().step_arg, 2.0f64.powi(-10));
    assert!(DyadicClock3::new(2.0f64.powi(36), 1., 1.).is_err());
    assert!(DyadicClock3::new(0., 1., 2.0f64.powi(36)).is_err());
    assert!(DyadicClock3::new(0., f64::from_bits(1), f64::from_bits(1)).is_err());
    for (t, h, u) in [
        (f64::NAN, 1., 1.),
        (0., 0., 1.),
        (0., 1., -1.),
        (f64::MAX, f64::MAX, 1.),
    ] {
        assert!(DyadicClock3::new(t, h, u).is_err());
    }
}

#[test]
fn absolute_clock_and_elapsed_clock_round_separately() {
    // .75 * (1+2^-52) is exactly halfway. Subtract .75 before or after
    // rounding to expose double rounding in t0+RN(H*s).
    let c = DyadicClock3::new(-0.75, 1. + f64::EPSILON, 1.).unwrap();
    let t = c.stage(3 * (c.ticks() / 4)).unwrap();
    assert_eq!(t.time_arg, 3. * 2.0f64.powi(-54));
    assert_ne!(t.time_arg, t.elapsed_arg - 0.75);
    assert_eq!(t.elapsed_arg, 0.75 + f64::EPSILON);
    assert!(c.stage(c.ticks() + 1).is_err());
    assert!(c.interval(3, 3).is_err());
}

#[test]
fn both_algebraic_midpoint_ties_and_near_ties_use_exact_order() {
    let k = 350001u32;
    let center = D::dyadic(u64::from(2 * k + 1), 21);
    let twice = center.add(&center).unwrap();
    for quartic in [false, true] {
        let p = arch(center.clone(), D::dyadic(3, 36), quartic);
        let win = Window::new(&p, 48, 1).unwrap();
        assert_eq!(win.sum_cmp(&twice).unwrap(), Ordering::Equal);
        let narrow = D::dyadic(1, 54);
        assert_eq!(
            win.sum_cmp(&twice.add(&narrow).unwrap()).unwrap(),
            Ordering::Less
        );
        assert_eq!(
            win.sum_cmp(&twice.sub(&narrow).unwrap()).unwrap(),
            Ordering::Greater
        );
        let clock = DyadicClock3::new(0., 1., 1.).unwrap();
        let mut seen = Vec::new();
        let selection = win
            .select(clock, |t| {
                seen.push(t.tick);
                Ok((seen.len() == 4).then_some(t.tick))
            })
            .unwrap();
        assert_eq!(seen, [k, k + 1, k - 1, k + 2]);
        assert_eq!(selection.chosen.unwrap().1, k + 2);
        assert_eq!(selection.rejected.len(), 3);
        assert!(
            selection
                .rejected
                .iter()
                .all(|(_, e)| *e == MissedStage3::CloudFaceAbsent)
        );
    }
}

#[test]
fn an_actual_absolute_time_outside_the_face_cannot_satisfy_coverage() {
    let c = DyadicClock3::new(2.0f64.powi(35), 1.1, 1.).unwrap();
    assert_eq!(c.fraction_bits(), 10);
    let p = arch(D::dyadic(1, 1), D::dyadic(1, 88), false);
    let win = Window::new(&p, 48, 1).unwrap();
    let r = win
        .select(c, |_| -> Result<Option<()>> {
            panic!("cloud should be skipped")
        })
        .unwrap();
    assert!(r.chosen.is_none());
    assert_eq!(
        r.rejected,
        [(c.stage(512).unwrap(), MissedStage3::TimeOutsideComponent)]
    );
}

#[test]
fn no_grid_tick_and_an_inconclusive_cloud_have_distinct_outcomes() {
    let c = DyadicClock3::new(0., 1., 1.).unwrap();
    let p = arch(D::dyadic(700003, 21), D::dyadic(1, 46), false);
    let win = Window::new(&p, 50, 1).unwrap();
    let r = win
        .select(c, |_| -> Result<Option<()>> {
            panic!("empty clock window")
        })
        .unwrap();
    assert!(r.chosen.is_none() && r.rejected.is_empty());
    let wide = arch(D::dyadic(700003, 21), D::dyadic(1, 34), false);
    let win = Window::new(&wide, 50, 1).unwrap();
    let err = GeometryError3::Unrepresentable("uncertain all-halfspace test");
    let mut calls = 0;
    let result = win.select(c, |_| -> Result<Option<()>> {
        calls += 1;
        Err(err.clone())
    });
    assert!(matches!(
        result,
        Err(GeometryError3::Unrepresentable(
            "uncertain all-halfspace test"
        ))
    ));
    assert_eq!(calls, 1);
}

#[test]
fn zero_area_at_a_root_and_tangencies_never_supply_an_interior_stage() {
    let c = DyadicClock3::new(0., 1., 1.).unwrap();
    let p = arch(D::dyadic(1, 1), D::dyadic(1, 40), false);
    let win = Window::new(&p, 48, 1).unwrap();
    let mut tried = Vec::new();
    let r = win
        .select(c, |t| {
            tried.push(t.tick);
            Ok(None::<()>)
        })
        .unwrap();
    assert_eq!(tried, [c.ticks() / 2]);
    assert!(r.chosen.is_none());
    assert!(
        !win.contains_elapsed(&D::dyadic(u64::from(c.ticks() / 2 - 1), 20), &D::one())
            .unwrap()
    );
    let tangent = arch(D::dyadic(1, 1), D::zero(), false);
    assert!(Window::new(&tangent, 48, 1).is_err());
}

#[test]
fn compulsory_knots_enter_heun_with_the_two_actual_neighbour_weights() {
    let c = DyadicClock3::new(0., 0.5, 1.).unwrap();
    let witness = c.ticks() / 3;
    for level in [8, 9, 10] {
        let knots = c.branch(level, &[witness, witness]).unwrap();
        assert_eq!(knots.first(), Some(&0));
        assert_eq!(knots.last(), Some(&c.ticks()));
        assert_eq!(knots.len(), (1 << level) + 2);
        let i = knots.binary_search(&witness).unwrap();
        let mut weight = 0.;
        let mut duration = 0.;
        for pair in knots.windows(2) {
            let segment = c.interval(pair[0], pair[1]).unwrap();
            duration += segment.step_arg;
            for t in [segment.begin, segment.end] {
                if t.tick == witness {
                    weight += segment.endpoint_weight;
                }
            }
        }
        assert_eq!(duration, 0.5);
        let expected = 0.25 * f64::from(knots[i + 1] - knots[i - 1]) / f64::from(c.ticks());
        assert_eq!(weight, expected);
        assert!(weight > 0.);
    }
    assert!(c.branch(7, &[]).is_err());
    assert!(c.branch(10, &[c.ticks()]).is_err());
    assert_eq!(c.branch(8, &[c.ticks() / 2]).unwrap().len(), 257);
}

fn bracket(lower: u64, upper: u64) -> DyadicRoot3 {
    DyadicRoot3 {
        lower,
        upper,
        multiplicity: 1,
    }
}

#[test]
fn macro_refinement_includes_every_local_contact_tick_and_preserves_the_path() {
    let denominator = 1u32 << 20;
    let center = denominator / 4;
    let roots = [
        bracket(u64::from(center - 3), u64::from(center - 3)),
        bracket(u64::from(center + 3), u64::from(center + 3)),
    ];
    let mut old = Vec::new();
    for count in [1, 2, 4] {
        let c = MacroPartition3::new(0., 0.1, 1., count).unwrap();
        let knots = c.knots(roots, 20, 10, count * center).unwrap();
        let lo = count * (center - 3);
        let hi = count * (center + 3);
        assert!(
            knots
                .iter()
                .copied()
                .filter(|k| (lo..=hi).contains(k))
                .eq(lo..=hi)
        );
        assert!(knots.iter().all(|k| k % 1024 == 0 || (lo..=hi).contains(k)));
        assert!(old.iter().all(|&k| knots.binary_search(&(2 * k)).is_ok()));
        for (a, b, local) in c.spans() {
            assert_eq!(b - a, denominator);
            assert_eq!(local.ticks(), denominator);
            assert!(knots.binary_search(&a).is_ok() && knots.binary_search(&b).is_ok());
            assert_eq!(
                local.stage(0).unwrap().time_arg,
                c.stage(a).unwrap().time_arg
            );
            assert_eq!(
                local.stage(local.ticks()).unwrap().elapsed_arg,
                0.1 / f64::from(count)
            );
        }
        let midpoint = c.stage(count * center).unwrap();
        assert_eq!(midpoint.elapsed_arg, 0.1 * 0.25);
        assert_eq!(midpoint.time_arg, midpoint.elapsed_arg);
        for pair in knots.windows(2) {
            let step = c.interval(pair[0], pair[1]).unwrap();
            assert_eq!(
                step.step_arg,
                0.1 * (f64::from(pair[1] - pair[0]) / f64::from(count * denominator))
            );
            assert_eq!(step.endpoint_weight, 0.5 * step.step_arg);
        }
        old = knots;
    }
}

#[test]
fn an_event_crossing_a_macro_boundary_uses_both_physical_weights_once() {
    let c = MacroPartition3::new(0., 1., 1., 2).unwrap();
    let seam = 1u32 << 20;
    let roots = [
        bracket(u64::from(seam - 2), u64::from(seam - 1)),
        bracket(u64::from(seam + 1), u64::from(seam + 2)),
    ];
    let knots = c.knots(roots, 21, 10, seam).unwrap();
    let j = knots.binary_search(&seam).unwrap();
    assert_eq!(
        &knots[j - 2..=j + 2],
        &[seam - 2, seam - 1, seam, seam + 1, seam + 2]
    );
    assert_eq!(knots.iter().filter(|&&k| k == seam).count(), 1);
    let left = c.interval(seam - 1, seam).unwrap();
    let right = c.interval(seam, seam + 1).unwrap();
    assert_eq!(left.end, right.begin);
    assert_eq!(
        left.endpoint_weight + right.endpoint_weight,
        2.0f64.powi(-21)
    );
    assert!(c.interval(seam - 1, seam + 1).is_err());
}

#[test]
fn different_local_resolution_limits_reject_unavailable_physical_ticks() {
    let c = MacroPartition3::new(2.0f64.powi(25) - 0.5, 2., 1., 2).unwrap();
    let seam = 1u32 << 20;
    assert_eq!(
        c.spans()
            .map(|(_, _, l)| l.fraction_bits())
            .collect::<Vec<_>>(),
        [20, 19]
    );
    let roots = [
        bracket(u64::from(seam - 3), u64::from(seam - 3)),
        bracket(u64::from(seam + 3), u64::from(seam + 3)),
    ];
    let knots = c.knots(roots, 21, 10, seam).unwrap();
    let j = knots.binary_search(&seam).unwrap();
    assert_eq!(
        &knots[j - 2..=j + 2],
        &[seam - 2, seam - 1, seam, seam + 2, seam + 4]
    );
    assert!(c.stage(seam + 1).is_err() && c.interval(seam, seam + 1).is_err());
    assert!(c.knots(roots, 21, 10, seam + 1).is_err());
    assert!(c.interval(seam, seam + 2).is_ok());
}

#[test]
fn partition_rejects_unsupported_splits_durations_and_levels() {
    for count in [0, 3, 5, u32::MAX] {
        assert!(MacroPartition3::new(0., 1., 1., count).is_err());
    }
    assert!(MacroPartition3::new(0., f64::from_bits(3), 1., 2).is_err());
    assert!(MacroPartition3::new(2.0f64.powi(35), 1., 1., 2).is_err());
    let c = MacroPartition3::new(0., 1., 1., 1).unwrap();
    let roots = [bracket(1, 1), bracket(3, 3)];
    assert!(c.knots(roots, 20, 21, 2).is_err());
    assert!(c.knots(roots, 20, 10, 3).is_err());
}

#[test]
fn refined_contact_levels_preserve_guards_and_nest_on_the_same_clock() {
    let c = DyadicClock3::new(0., 1., 1.).unwrap();
    let left = 100_001;
    let right = 101_301;
    let witness = 100_653;
    let roots = [
        bracket(u64::from(left) * 16 + 2, u64::from(left) * 16 + 3),
        bracket(u64::from(right) * 16 - 7, u64::from(right) * 16 - 6),
    ];
    let mut previous = Vec::new();
    for (level, max_gap) in [(8, 32), (9, 16), (10, 8), (20, 1)] {
        let set = contact_ticks(c, level, roots, 24, witness).unwrap();
        assert_eq!(set.first(), Some(&left));
        assert_eq!(set.last(), Some(&right));
        assert!(set.binary_search(&witness).is_ok());
        assert!(
            set.windows(2)
                .all(|p| p[1] > p[0] && p[1] - p[0] <= max_gap)
        );
        assert!(previous.iter().all(|k| set.binary_search(k).is_ok()));
        previous = set;
    }
    assert_eq!(previous.len(), (right - left + 1) as usize);
}

#[test]
fn refined_clock_resolves_exposure_with_the_actual_trapezoid_weights() {
    let c = DyadicClock3::new(0., 1., 1.).unwrap();
    let birth = 100_100;
    let death = 101_124;
    let witness = (birth + death) / 2;
    let roots = [birth, death].map(|k| bracket(u64::from(k), u64::from(k)));
    let sample = |k: u32| {
        let x = (f64::from(k) - f64::from(birth)) / f64::from(death - birth);
        (x * (1. - x)).max(0.)
    };
    let integrate = |extra: &[u32]| {
        c.branch(8, extra)
            .unwrap()
            .windows(2)
            .map(|p| {
                c.interval(p[0], p[1]).unwrap().endpoint_weight * (sample(p[0]) + sample(p[1]))
            })
            .sum::<f64>()
    };
    let exact = f64::from(death - birth) / (6. * f64::from(c.ticks()));
    assert!((integrate(&[witness]) / exact - 1.).abs() > 0.01);
    let refined = contact_ticks(c, 8, roots, 20, witness).unwrap();
    assert!((integrate(&refined) / exact - 1.).abs() < 0.001);
}

#[test]
fn component_grid_saturates_at_one_tick_and_rejects_unusable_witnesses() {
    let c = DyadicClock3::new(0., 1., 1.).unwrap();
    let shift = 1u64 << 40;
    let top = 1u64 << 60;
    let lower = [bracket(0, 1), bracket(2 * shift + 1, 2 * shift + 2)];
    assert_eq!(contact_ticks(c, 8, lower, 60, 1).unwrap(), [1, 2, 3]);
    let upper = [
        bracket(top - 3 * shift, top - 3 * shift),
        bracket(top - 1, top),
    ];
    let end = c.ticks();
    assert_eq!(
        contact_ticks(c, 8, upper, 60, end - 1).unwrap(),
        [end - 3, end - 2, end - 1]
    );
    assert!(contact_ticks(c, 8, lower, 60, 3).is_err());
    assert!(contact_ticks(c, 7, lower, 60, 1).is_err());
    assert!(contact_ticks(c, 8, lower, 0, 1).is_err());
    assert!(contact_ticks(c, 8, [lower[1], lower[0]], 60, 1).is_err());
    assert!("contact".parse::<FaceSampling3>().is_err());
    assert_eq!("contact-refined".parse::<FaceSampling3>().unwrap() as u8, 2);
}

#[test]
fn certified_component_adds_nested_guards_and_keeps_a_full_path_witness() {
    let clock = DyadicClock3::new(0., 1., 1.).unwrap();
    let left = 100_001;
    let right = 101_301;
    let witness = 100_653;
    let bounds = [
        [16 * left + 2, 16 * left + 3],
        [16 * right - 7, 16 * right - 6],
    ];
    let mut previous = Vec::new();
    for (level, gap) in [(8, 32), (9, 16), (10, 8)] {
        let added = clock.component_knots(level, bounds, 24, witness).unwrap();
        assert_eq!(added.first().copied(), Some(left as u32));
        assert_eq!(added.last().copied(), Some(right as u32));
        assert!(added.binary_search(&witness).is_ok());
        assert!(added.windows(2).all(|p| p[1] - p[0] <= gap));
        assert!(previous.iter().all(|k| added.binary_search(k).is_ok()));
        previous = added;
    }
    assert_eq!(
        clock
            .component_knots(8, [[0; 2], [1 << 24; 2]], 24, witness)
            .unwrap(),
        [witness]
    );
    assert!(clock.component_knots(8, bounds, 24, left as u32).is_err());
}

#[test]
fn capped_window_resolves_a_roundoff_sized_terminal_tail() {
    let end = 1.;
    let start = 0.75;
    let limit = 0.25 - 2_f64.powi(-40);
    let short_start = start + limit;
    assert!(DyadicClock3::new(short_start, end - short_start, 1.).is_err());

    let first = DyadicClock3::capped(start, limit, end, 1.).unwrap();
    let middle = first.stage(first.ticks()).unwrap();
    assert_eq!(middle.time_arg, 0.875);
    assert_eq!(middle.elapsed_arg, 0.125);
    let second = DyadicClock3::capped(middle.time_arg, limit, end, 1.).unwrap();
    assert_eq!(second.stage(second.ticks()).unwrap().time_arg, end);
    assert_eq!(second.stage(second.ticks()).unwrap().elapsed_arg, 0.125);
    for level in [8, 9, 10] {
        assert_eq!(first.branch(level, &[]).unwrap().len(), (1 << level) + 1);
        assert_eq!(second.branch(level, &[]).unwrap().len(), (1 << level) + 1);
    }

    let ordinary = DyadicClock3::capped(0., limit, end, 1.).unwrap();
    assert_eq!(ordinary.stage(ordinary.ticks()).unwrap().elapsed_arg, limit);
    assert!(DyadicClock3::capped(end, limit, end, 1.).is_err());
}

#[test]
fn coarse_schedule_keeps_every_contact_without_filling_long_lifetimes() {
    let clock = DyadicClock3::new(0., 1., 1.).unwrap();
    let grid = u64::from(clock.ticks());
    let bounds = |left: u64, right: u64| {
        [
            [16 * left + 2, 16 * left + 3],
            [16 * right - 7, 16 * right - 6],
        ]
    };
    // Born in the first third and alive at the end of the macro interval.
    let born = 333_333;
    let tail = [[16 * born + 2, 16 * born + 3], [16 * grid; 2]];
    let witness = 700_001;
    let long = clock.coarse_component_knots(3, tail, 24, witness).unwrap();
    assert!(long.binary_search(&(born as u32)).is_ok());
    assert!(long.binary_search(&witness).is_ok());
    let knots = clock.coarse_branch(3, &long).unwrap();
    assert_eq!(knots.len() - 1, 10);
    let fine = clock.component_knots(8, tail, 24, witness).unwrap();
    assert!(clock.branch(8, &fine).unwrap().len() > 257);

    // A transient component is still resolved between its own guards.
    let (left, right, middle) = (100_001, 101_301, 100_653);
    let mut previous: Vec<u32> = Vec::new();
    for base in 3..=7 {
        let added = clock
            .coarse_component_knots(base, bounds(left, right), 24, middle)
            .unwrap();
        assert_eq!(added.first().copied(), Some(left as u32));
        assert_eq!(added.last().copied(), Some(right as u32));
        assert!(added.binary_search(&middle).is_ok());
        let widest = added.windows(2).map(|p| p[1] - p[0]).max().unwrap();
        assert!(widest <= (right - left) as u32 / (1 << (base - 1)));
        assert!(previous.iter().all(|k| added.binary_search(k).is_ok()));
        previous = added;
    }
    for base in [0, 2, 8] {
        assert!(clock.coarse_branch(base, &[1]).is_err());
        assert!(
            clock
                .coarse_component_knots(base, tail, 24, witness)
                .is_err()
        );
    }
    // A uniform grid without events may be coarser.
    assert_eq!(clock.coarse_branch(1, &[]).unwrap().len(), 3);
    assert!(clock.coarse_branch(0, &[]).is_err());
    assert!(clock.coarse_branch(8, &[]).is_err());
    assert!(clock.coarse_branch(3, &[0]).is_err());
}
