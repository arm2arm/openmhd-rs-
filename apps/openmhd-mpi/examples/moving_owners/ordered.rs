//! Exercise collective failure, idle ranks and retry without a trajectory.
use super::*;

pub(super) fn check(l: &MpiLayout<'_>) -> Result<()> {
    let n = l.ranks().get();
    if n < 3 {
        return Err("ordered fold check needs at least three ranks".into());
    }
    let seed = [0u8; 8];
    let path = (0..n).rev().collect::<Vec<_>>();
    let expect_failure = |result: std::result::Result<Vec<u8>, String>| -> Result<()> {
        l.agree(&[u8::from(result.is_err())])?;
        result.err().ok_or("accepted an invalid ordered fold")?;
        Ok(())
    };
    let copy = |_: usize, bytes: &[u8]| Ok(bytes.to_vec());
    for bad in [&[][..], &[0, 0], &[n]] {
        expect_failure(l.ordered_fold(bad, &seed, &copy))?;
    }
    let wrong = if l.rank() == 0 { &path[1..] } else { &path[..] };
    expect_failure(l.ordered_fold(wrong, &seed, &copy))?;
    let width = if l.rank() == 1 { 7 } else { 8 };
    expect_failure(l.ordered_fold(&path, &seed[..width], &copy))?;
    expect_failure(l.ordered_fold(&path, &seed, &|i, v| {
        Ok(v[..if i == 1 { 7 } else { 8 }].to_vec())
    }))?;
    for stop in [0, 1, n - 1] {
        let visited = std::cell::Cell::new(false);
        expect_failure(l.ordered_fold(&path, &seed, &|i, v| {
            visited.set(true);
            if i == stop {
                Err("injected failure".into())
            } else {
                Ok(v.to_vec())
            }
        }))?;
        let valid = visited.get() == (n - 1 - l.rank() <= stop);
        l.agree(&[u8::from(valid)])?;
        if !valid {
            return Err("fold continued after a failed participant".into());
        }
    }
    for route in [&path[..], &path[1..], &path[..1]] {
        let answer = l.ordered_fold(route, &seed, &|i, v| {
            if route[i] != l.rank() || v != (i as u64).to_le_bytes() {
                return Err("misordered participant".into());
            }
            Ok(((i + 1) as u64).to_le_bytes().to_vec())
        })?;
        if answer != (route.len() as u64).to_le_bytes() {
            return Err("incorrect retry".into());
        }
    }
    println!("ORDERED {} {n} route width failures idle retry", l.rank());
    Ok(())
}
