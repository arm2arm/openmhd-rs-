//! Box diagnostics at the stationary limit and on normal material.
#[path = "../examples/cosmic-box.rs"]
#[allow(dead_code)]
mod driver;

#[test]
fn stationary_and_moving_boxes() {
    assert_eq!(driver::momentum_drift([0.; 3], 0.).unwrap(), 0.);
    assert_eq!(driver::momentum_drift([0.; 3], 4.).unwrap(), 0.);
    assert_eq!(driver::momentum_drift([2., -3., 1.], 6.).unwrap(), 0.5);
}

#[test]
fn invalid_momentum_is_not_stationary() {
    assert!(driver::momentum_drift([1., 0., 0.], 0.).is_err());
    assert!(driver::momentum_drift([f64::NAN, 0., 0.], 0.).is_err());
    assert!(driver::momentum_drift([0., f64::NAN, 0.], 1.).is_err());
    for size in [-1., f64::INFINITY, f64::NAN] {
        assert!(driver::momentum_drift([0.; 3], size).is_err());
    }
}
