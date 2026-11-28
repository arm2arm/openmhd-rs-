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
