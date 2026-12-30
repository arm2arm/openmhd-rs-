use super::*;
use crate::peers::{exchange_sized, local, noted};

fn check(s: Statistics, n: u64, calls: u64, sent: u64, received: u64, reduced: u64) {
    assert_eq!(
        (s.invocations, s.calls, s.sent, s.received, s.reduced),
        (n, calls, sent, received, reduced)
    );
    assert!(s.elapsed >= s.communication);
}

#[test]
fn one_peer_excludes_self_and_tracks_nested_calls() {
    local::run(1, |_| {
        let (_, stats) = measure(current().unwrap(), || {
            let p = current().unwrap();
            phase("outer", || {
                for _ in 0..2 {
                    noted("inner", || p.sum(&mut [3, 4]).unwrap());
                }
                assert_eq!(p.gather(vec![7.], &[0]).unwrap(), [7.]);
                p.broadcast(vec![], &[0]).unwrap();
            });
            p.most(&mut [0.]).unwrap();
            exchange_sized(&*p, vec![vec![]]).unwrap();
        });
        check(stats.total, 1, 7, 0, 0, 5);
        check(stats.phases["inner"], 2, 2, 0, 0, 4);
        check(stats.phases["outer"], 1, 4, 0, 0, 4);
        assert!(current().unwrap().profiler().is_none());
    });
}

#[test]
fn three_peers_count_remote_words_once_per_recipient() {
    let totals = local::run_divided(3, |r| {
        let (_, stats) = measure(current().unwrap(), || {
            let p = current().unwrap();
            assert!(p.own_polygons());
            let mut messages = vec![vec![]; 3];
            messages[(r + 1) % 3] = vec![r as f64; r];
            let incoming = phase("ring", || exchange_sized(&*p, messages).unwrap());
            let previous = (r + 2) % 3;
            assert_eq!(incoming[previous], vec![previous as f64; previous]);
            let mut lengths = [1, 2, 3];
            lengths[r] = 0;
            let block = vec![r as f64; r + 1];
            let rows = p.broadcast(block.clone(), &lengths).unwrap();
            let joined = p.gather(block, &lengths).unwrap();
            assert_eq!(rows.concat(), joined);
            assert_eq!(joined, [0., 1., 1., 2., 2., 2.]);
            let mut sum = [r as i64, 1];
            p.sum(&mut sum).unwrap();
            assert_eq!(sum, [3, 3]);
            let mut max = [r as f64];
            p.most(&mut max).unwrap();
            assert_eq!(max, [2.]);
        });
        let (sent, received) = (2 + r as u64, 2 + ((r + 2) % 3) as u64);
        check(stats.phases["ring"], 1, 2, sent, received, 0);
        check(
            stats.total,
            1,
            6,
            sent + 4 * (r as u64 + 1),
            received + 2 * (5 - r as u64),
            3,
        );
        stats.total
    });
    assert_eq!(totals.iter().map(|s| s.sent).sum::<u64>(), 33);
    assert_eq!(totals.iter().map(|s| s.received).sum::<u64>(), 33);
}

#[test]
fn rejected_message_and_unwinding_restore_scope() {
    local::run(1, |_| {
        let original = current().unwrap();
        let (answer, report) = measure(original.clone(), || {
            current().unwrap().exchange(vec![vec![]], &[1])
        });
        assert!(answer.is_err());
        check(report.total, 1, 1, 0, 0, 0);
        let aborted = std::panic::catch_unwind(|| {
            measure(current().unwrap(), || {
                phase("abort", || panic!("trial aborted"))
            })
        });
        assert!(aborted.is_err());
        assert!(Arc::ptr_eq(&original, &current().unwrap()));
        assert_eq!(phase("disabled", || 7), 7);
    });
}
