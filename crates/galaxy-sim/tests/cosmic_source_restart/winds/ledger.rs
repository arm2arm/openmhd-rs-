use super::*;

// Small one-writer fixture. Recompute every digest so a checksum
// failure cannot hide an invalid relationship between header fields.
fn seal(bytes: &mut [u8], stars: usize) {
    let key = Sha256::digest(&bytes[..2016]);
    bytes[2016..2048].copy_from_slice(&key);
    let mut at = 2048;
    for size in [64 * 120, 64 * 56, stars * 112] {
        assert!(size > 0 && stars <= 256);
        let end = at + size;
        let hash = Sha256::new()
            .chain_update(key)
            .chain_update((at as u64).to_le_bytes())
            .chain_update(&bytes[at..end])
            .finalize();
        bytes[end..end + 32].copy_from_slice(&hash);
        at = end + 32;
    }
    assert_eq!(at, bytes.len());
}

#[test]
fn rehashed_inconsistent_energy_headers_are_rejected() {
    // C3part03, particle clock, K08, one writer, full 4³ dense box.
    const BUDGET: usize = 32 + 32 + 176 + 32 + 112;
    const EXPECTED: usize = BUDGET + 136 + 3 * 8;
    const WIND: usize = BUDGET + 272 + 208;
    const LAST: usize = WIND + 5 * 8;
    const TOTAL: usize = WIND + 6 * 8;
    let dir = Scratch::new("wind-accounting");
    let path = dir.0.join("seed");
    for steps in [1, 2] {
        let run = local::run(1, |rank| {
            let mut u = initialize(rank, 1);
            u.step_particle_blocks(HOLE.seed_a, 1., 8).unwrap();
            if steps == 2 {
                u.step_particle_blocks(END, 1., 8).unwrap();
            }
            u.write_divided_checkpoint_with_clock(&path, CLOCK).unwrap();
            u
        });
        let s = run[0].sources().unwrap();
        let data = fs::read(&path).unwrap();
        let mut bytes = data.clone();
        seal(&mut bytes, s.stars.len());
        assert_eq!(bytes, data);
        let total = s.total.scaled_wind;
        assert!(total > 0.);
        let mut corrupt = vec![
            (EXPECTED, 2. * s.total.expected),
            (TOTAL, 2. * total),
            (TOTAL, s.last.scaled_wind),
        ];
        if steps == 1 {
            corrupt.pop();
        } else {
            // These launches cannot fit into just the first interval.
            // Zeroing the final work alone still satisfies the bounds
            // on total work, so the count must constrain the last step.
            assert!(s.wind_budget().unwrap().launched.events > 64 / 2);
        }
        corrupt.push((LAST, 0.));
        for (at, value) in corrupt {
            let mut bad = data.clone();
            bad[at..at + 8].copy_from_slice(&value.to_le_bytes());
            assert_ne!(bad, data);
            seal(&mut bad, s.stars.len());
            fs::write(&path, bad).unwrap();
            assert_eq!(
                local::run(3, |_| restore(&path, config(1e8), CLOCK).is_err()),
                vec![true; 3]
            );
        }
        fs::write(&path, data).unwrap();
        assert_eq!(
            local::run(3, |_| restore(&path, config(1e8), CLOCK).is_ok()),
            vec![true; 3]
        );
    }
}
