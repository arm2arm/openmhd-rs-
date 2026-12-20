"""Instrument a disposable copy of moving.rs via stdin and stdout."""
import hashlib
import sys

NEEDLE = "        self.advance_inner(ranks, transfers, None, None, &mut Work::default())"
REPLACEMENT = """        let start = std::time::Instant::now();
        let mut work = Work {
            profile: Some(MovingProfile3::default()),
            ..Work::default()
        };
        let report = self.advance_inner(ranks, transfers, None, None, &mut work)?;
        let duration = start.elapsed();
        let p = work.profile.unwrap();
        eprintln!(
            "CLOCK {} {} {} {} {} {} {} {} {} {} {} {}",
            duration.as_nanos(),
            p.opening.as_nanos(),
            p.geometry.as_nanos(),
            p.tessellation.as_nanos(),
            p.prediction.as_nanos(),
            p.rates.as_nanos(),
            p.correction.as_nanos(),
            p.path_proof.as_nanos(),
            p.quadratic_fits,
            p.linear_fits,
            p.cells,
            p.workers,
        );
        Ok(report)"""
EXPECTED = "a49cb0d7188ab144eb801b5782a002dea007bedc171cfabbeba2d3d7e2df0798"


def instrument(source):
    if source.count(NEEDLE) != 1:
        raise ValueError("unexpected advance entry points")
    patched = source.replace(NEEDLE, REPLACEMENT).encode()
    if hashlib.sha256(patched).hexdigest() != EXPECTED:
        raise ValueError("source differs from the measured revisions")
    return patched


if __name__ == "__main__":
    sys.stdout.buffer.write(instrument(sys.stdin.read()))
