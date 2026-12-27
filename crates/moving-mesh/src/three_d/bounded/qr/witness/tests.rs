use super::super::{ONE, factor, weighted::fit};
use super::*;
use crate::three_d::bounded::{Attempt, Field, design::Rank};
use std::io::Write as _;

mod graphs;

// A reader just for this wire. Resolve each key back to its audit entry,
// independently of writer traversal, and count the unique legal keys.
fn take(s: &mut &str, token: &str) {
    *s = s
        .strip_prefix(token)
        .unwrap_or_else(|| panic!("expected {token}"));
}

fn until<'a>(s: &mut &'a str, token: &str) -> &'a str {
    let (value, rest) = s.split_once(token).unwrap();
    *s = rest;
    value
}

fn check_hex(s: &mut &str, score: f64) {
    take(s, "\"");
    let digits = until(s, "\"");
    assert_eq!(digits.len(), 16);
    assert!(
        digits
            .bytes()
            .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
    );
    assert_eq!(u64::from_str_radix(digits, 16).unwrap(), score.to_bits());
}

fn check_point(s: &mut &str, x: &Value) {
    take(s, "[");
    check_hex(s, x.score);
    let (lo, hi) = x.proof().endpoints();
    for p in [lo, hi] {
        take(s, ",[");
        let sign = until(s, ",").parse::<i8>().unwrap();
        take(s, "-288,[");
        let words: Vec<_> = until(s, "]]")
            .split(',')
            .map(|w| w.parse::<u32>().unwrap())
            .collect();
        assert_eq!(words.len(), 16);
        assert_eq!(sign == 0, words.iter().all(|&w| w == 0));
        assert_eq!((sign, -288, words.as_slice()), p.parts());
    }
    take(s, "]");
}

fn dictionary(s: &mut &str, a: &Audit, metrics: bool) {
    let mut keys = BTreeSet::new();
    let index = |v: &str| {
        let i = v.parse::<usize>().unwrap();
        assert_eq!(i.to_string(), v);
        i
    };
    take(s, "{");
    while !s.starts_with('}') {
        if !keys.is_empty() {
            take(s, ",");
        }
        take(s, "\"");
        let key = until(s, "\":");
        assert!(keys.insert(key));
        let x = match (metrics, key.split('.').collect::<Vec<_>>().as_slice()) {
            (false, ["size", j]) => &a.sizes[index(j)],
            (false, ["unit", j, i]) => &a.unit[index(j)][index(i)],
            (false, ["tail", i]) => &a.steps[index(i)].tail,
            (false, ["vv", i]) => &a.steps[index(i)].vv,
            (false, ["tau", i]) => &a.steps[index(i)].tau,
            (false, ["R", i, j]) if index(i) <= index(j) => &a.r[index(i)][index(j)],
            (false, ["Z", i, j]) => &a.z[index(i)][index(j)],
            (false, ["inv", i, j]) => &a.metrics.inverse[index(i)][index(j)],
            (false, ["norm", "R"]) => &a.metrics.norm_r,
            (false, ["norm", "inv"]) => &a.metrics.norm_inverse,
            (true, ["rho", i]) => &a.metrics.rho[index(i)],
            (true, ["kappa_F"]) => &a.metrics.kappa_f,
            _ => panic!("unexpected key {key}"),
        };
        check_point(s, x);
    }
    take(s, "}");
    let n = a.sizes.len();
    let m = a.unit[0].len();
    let count = if metrics {
        n + 1
    } else {
        n * (m + 4) + n * (n + 1) / 2 + a.z.len() * (m - n) + n * n + 2
    };
    assert_eq!(keys.len(), count);
}

fn roundtrip(mut s: &str, kind: &str, ids: &[usize], a: &Audit, verdict: &str) {
    let list = |v: &[usize]| format!("{v:?}").replace(' ', "");
    take(
        &mut s,
        &format!(
            r#"{{"kind":"{kind}","ids":{},"pivots":{},"scores":["#,
            list(ids),
            list(&a.pivots)
        ),
    );
    for (i, step) in a.steps.iter().enumerate() {
        take(&mut s, if i == 0 { "[" } else { ",[" });
        for (j, &(id, score)) in step.scores.iter().enumerate() {
            if j != 0 {
                take(&mut s, ",");
            }
            take(&mut s, &format!("[{id},"));
            check_hex(&mut s, score);
            take(&mut s, "]");
        }
        take(&mut s, "]");
    }
    let beta: Vec<_> = a.steps.iter().map(|step| step.beta_sign).collect();
    take(
        &mut s,
        &format!(
            r#"],"beta_signs":{beta:?},"null_signs":{:?},"cuts":"#,
            a.null_signs
        )
        .replace(' ', ""),
    );
    dictionary(&mut s, a, false);
    take(&mut s, r#","metrics":"#);
    dictionary(&mut s, a, true);
    assert_eq!(s, format!(r#","verdict":"{verdict}"}}"#));
}

// Select one test per workflow. Only publish a fully checked record and
// never overwrite a previous workflow's file.
fn emit(json: String) {
    if let Some(path) = std::env::var_os("OPENMHD_QR_WITNESS") {
        let mut file = std::fs::File::create_new(&path).unwrap();
        if let Err(e) = writeln!(file, "{json}").and_then(|_| file.sync_all()) {
            let _ = std::fs::remove_file(path);
            panic!("writing witness failed: {e}");
        }
    } else {
        println!("\n{json}");
    }
}

fn identity(swapped: bool) -> Factor {
    let mut cols = [vec![1., 0., 0.], vec![0., 1., 0.]];
    let mut ids = [0, 3];
    if swapped {
        cols.reverse();
        ids.reverse();
    }
    factor(Kind::Constraints, &ids, &cols).unwrap()
}

#[test]
fn witness_identity() {
    let f = identity(false);
    let json = f.witness_json().unwrap();
    roundtrip(&json, "constraints", &[0, 3], f.audit(), "admissible");
    assert_eq!(f.witness_json().unwrap(), json);
    assert_eq!(f.audit().null_signs, [1]);
    let reversed = identity(true);
    assert_eq!(reversed.audit().pivots, [0, 3]);
    roundtrip(
        &reversed.witness_json().unwrap(),
        "constraints",
        &[3, 0],
        reversed.audit(),
        "admissible",
    );
    emit(json);
}

#[test]
fn witness_repivot() {
    let ids = [0, 1, 2];
    let f = factor(
        Kind::Reduced,
        &ids,
        &[
            vec![-2., 0., 0., 0., 0.],
            vec![-3., 4., 0., 0., 0.],
            vec![0., 0., 7., 0., 0.],
        ],
    )
    .unwrap();
    assert_eq!(f.audit().pivots, [0, 2, 1]);
    let json = f.witness_json().unwrap();
    roundtrip(&json, "reduced", &ids, f.audit(), "admissible");
    emit(json);
}

fn rejected(x: f64, expected: &str) {
    let f = factor(
        Kind::Constraints,
        &[0, 1],
        &[vec![1., 0., 0.], vec![1., x, 0.]],
    )
    .unwrap();
    let json = f.witness_json().unwrap();
    roundtrip(&json, "constraints", &[0, 1], f.audit(), expected);
    assert_eq!(
        Refusal::Constraint(Box::new(f.audit))
            .witness_json()
            .unwrap(),
        json
    );
    emit(json);
}

#[test]
fn witness_rank_ratio() {
    rejected(1. / 17_179_869_184., "rank-ratio");
}

#[test]
fn witness_condition() {
    rejected(1. / 67_108_864., "condition");
}

#[test]
fn witness_unresolved() {
    // At binary64 1e-10 the exact normalized tail is just smaller
    // than the score. Its outward binary hull straddles the exact limit.
    rejected(1e-10, "BoundaryQRDecisionUnresolved");
}

#[test]
fn separate_score_and_proof() {
    let tiny = Value::input(1. / ((1_u64 << 60) as f64)).unwrap();
    let lost = ONE.add(tiny).unwrap().sub(ONE).unwrap().neg();
    assert_eq!(lost.score.to_bits(), (-0.0_f64).to_bits());
    assert_eq!(lost.proof(), tiny.neg().proof());
    assert_eq!(lost.bounds, [-tiny.score, 0.]);
    let mut encoded = String::new();
    points(&mut encoded)(format_args!("test"), &lost).unwrap();
    let mut s = encoded.strip_prefix(r#""test":"#).unwrap();
    check_point(&mut s, &lost);
    assert!(s.is_empty());
}

#[test]
fn malformed_audits() {
    let original = identity(false);
    let reject = |edit: fn(&mut Factor)| {
        let mut f = original.clone();
        edit(&mut f);
        assert_eq!(f.witness_json(), Err(Error::InvalidInput));
    };
    reject(|f| f.audit.sizes.clear());
    reject(|f| f.audit.unit[1].clear());
    reject(|f| f.audit.steps.clear());
    reject(|f| f.audit.steps[0].scores[0].0 = 3);
    reject(|f| f.audit.steps[0].scores[1].1 = f64::INFINITY);
    reject(|f| f.audit.steps[1].scores[0].0 = 0);
    reject(|f| f.audit.steps[0].v[1].score = f64::NAN);
    reject(|f| f.audit.steps[0].beta_sign *= -1);
    reject(|f| f.audit.steps[0].tau = ZERO);
    reject(|f| f.audit.pivots.reverse());
    reject(|f| f.slots.reverse());
    reject(|f| f.audit.r[1][0] = ONE);
    reject(|f| f.audit.r[0][0] = ZERO);
    reject(|f| f.audit.null_signs[0] = 0);
    reject(|f| f.audit.z[2].clear());
    reject(|f| f.audit.metrics.inverse[1].clear());
    reject(|f| f.audit.metrics.norm_r.score = f64::NAN);
    reject(|f| f.audit.metrics.norm_inverse.bounds[1] = f64::INFINITY);
    reject(|f| f.audit.metrics.rho.clear());
    reject(|f| f.audit.metrics.kappa_f.bounds = [4., 0.]);
    reject(|f| f.audit.metrics.verdict = Verdict::RankRatio);
    assert!(
        Refusal::Constraint(Box::new(original.audit))
            .witness_json()
            .is_err()
    );
    assert!(
        Refusal::ReducedArithmetic(Error::Rank)
            .witness_json()
            .is_err()
    );
}

#[test]
#[ignore = "REANA serial weighted witness"]
fn witness_thin() {
    let design = graphs::thin();
    assert_eq!(design.rank(), Rank::Full(10));
    let refusal = fit(&design).unwrap_err();
    let Refusal::Reduced(a) = &refusal else {
        panic!("missing completed thin QR")
    };
    assert_eq!(a.pivots, [0, 2, 1, 7, 6, 5, 3, 9, 4, 8]);
    assert!(a.r[9][9].bounds[0] > 0.);
    let [lo, hi] = a.metrics.rho[9].bounds;
    assert!(lo > 0. && hi < 1e-10 && a.metrics.kappa_f.bounds[0] > 1e8);
    let json = refusal.witness_json().unwrap();
    roundtrip(
        &json,
        "reduced",
        &(0..10).collect::<Vec<_>>(),
        a,
        "rank-ratio",
    );
    emit(json);
}

#[test]
#[ignore = "REANA serial weighted witness"]
fn witness_interior() {
    let cells = graphs::ring();
    for attempt in [Attempt::First, Attempt::Second] {
        let design = graphs::interior(&cells, attempt);
        assert!(matches!(
            fit(&design),
            Err(Refusal::Observations(Rank::InsufficientSurplus))
        ));
    }
    let design = graphs::interior(&cells, Attempt::Last);
    let map = fit(&design).unwrap();
    assert!(map.constraint.is_none());
    let json = map.reduced.witness_json().unwrap();
    roundtrip(
        &json,
        "reduced",
        &(0..10).collect::<Vec<_>>(),
        map.reduced.audit(),
        "admissible",
    );
    emit(json);
}

fn corner(field: Field, kind: Kind) {
    let design = graphs::corner(field);
    let map = fit(&design).unwrap();
    let constraint = map.constraint.as_ref().unwrap();
    let reduced_ids: Vec<_> = (0..design.dimension()).collect();
    let (factor, name, ids) = match kind {
        Kind::Constraints => (constraint, "constraints", &design.constraints().retained),
        Kind::Reduced => (&map.reduced, "reduced", &reduced_ids),
    };
    let json = factor.witness_json().unwrap();
    roundtrip(&json, name, ids, factor.audit(), "admissible");
    emit(json);
}

#[test]
#[ignore = "REANA serial weighted witness"]
fn witness_scalar_constraints() {
    corner(Field::CleaningScalar, Kind::Constraints);
}

#[test]
#[ignore = "REANA serial weighted witness"]
fn witness_scalar_reduced() {
    corner(Field::CleaningScalar, Kind::Reduced);
}

#[test]
#[ignore = "REANA serial weighted witness"]
fn witness_vector_constraints() {
    corner(Field::VectorPotential, Kind::Constraints);
}

#[test]
#[ignore = "REANA serial weighted witness"]
fn witness_vector_reduced() {
    corner(Field::VectorPotential, Kind::Reduced);
}
