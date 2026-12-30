//! Read-only diagnostic installed in the private source archive by stage.py.

use super::{ComovingParticle, K08, Universe, Vec3};
use crate::vector::{norm, sub};
use std::io::{BufWriter, Write};

const SIDE: usize = 16;
const N: usize = SIDE.pow(3);
const SHIFT: Vec3 = [25., 12.5, -12.5];

// Translate either species in its original x-fastest array.
fn partner(i: usize) -> usize {
    let a = (i % SIDE + 8) % SIDE;
    let b = (i / SIDE % SIDE + 4) % SIDE;
    let c = (i / SIDE.pow(2) % SIDE + 12) % SIDE;
    i / N * N + a + SIDE * (b + SIDE * c)
}

pub(super) fn symmetry(run: &Universe, matter: &[ComovingParticle]) {
    assert_eq!(matter.len(), 2 * N);
    assert_eq!(run.gas.len(), N);
    assert_eq!(run.dark.len(), N);
    assert!(run.stars().is_empty() && run.black_hole().is_none());
    assert_eq!(partner(1538), 586);
    for species in 0..2 {
        let mut worst = [0.0_f64; 4];
        let mut unequal = [0_u32; 4];
        let velocity = |k: usize| {
            if k < N {
                run.gas.cells[k].velocity()
            } else {
                run.dark[k - N].velocity
            }
        };
        for i in species * N..(species + 1) * N {
            let j = partner(i);
            let (p, q) = (&matter[i], &matter[j]);
            let delta = sub(sub(q.position(), p.position()), SHIFT);
            let dx = norm(run.gas.domain.nearest_image(delta));
            let dv = norm(sub(velocity(i), velocity(j)));
            let de = if species == 0 {
                (run.gas.cells[i].energy - run.gas.cells[j].energy).abs()
            } else {
                0.
            };
            for (k, e) in [dx, (p.mass() - q.mass()).abs(), dv, de]
                .into_iter()
                .enumerate()
            {
                assert!(e.is_finite());
                worst[k] = worst[k].max(e);
                unequal[k] += u32::from(e != 0.);
            }
        }
        println!(
            "SYM {{\"a\":{},\"species\":{species},\"unequal\":{unequal:?},\"max\":{worst:?}}}",
            run.a
        );
    }
}

pub(super) fn record(
    run: &Universe,
    model: &K08,
    matter: &[ComovingParticle],
    pm: &[f64],
    short: &[f64],
    total: &[f64],
    selected: Vec3,
) {
    assert_eq!(run.a, 0.0101);
    symmetry(run, matter);
    let anchor = run.dark[model.config.anchor].position;
    let r = model.config.radius(run.a);
    let distance = |i: usize| {
        norm(
            run.gas
                .domain
                .nearest_image(sub(matter[i].position(), anchor)),
        )
    };
    let inside = |i: usize| distance(i) <= r;
    let mut order: Vec<_> = (0..matter.len()).filter(|&i| inside(i)).collect();
    order.sort_by(|&i, &j| total[i].total_cmp(&total[j]));
    assert_eq!(matter[order[0]].position(), selected);
    let changed = (0..matter.len())
        .filter(|&i| inside(i) != inside(partner(i)))
        .count();
    let mut file = BufWriter::new(std::fs::File::create_new("ordering.tsv").unwrap());
    writeln!(file, "rank\tid\tx\ty\tz\tdistance\tpm\tshort\ttotal").unwrap();
    for (k, &i) in order.iter().enumerate() {
        assert_eq!(matter[i].id().entity().counter(), i as u64);
        assert!(total[i].is_finite());
        assert_eq!(pm[i] + short[i], total[i]);
        let [x, y, z] = matter[i].position();
        writeln!(
            file,
            "{}\t{i}\t{x}\t{y}\t{z}\t{}\t{}\t{}\t{}",
            k + 1,
            distance(i),
            pm[i],
            short[i],
            total[i]
        )
        .unwrap();
    }
    file.flush().unwrap();
    println!(
        "APERTURE {{\"anchor\":{anchor:?},\"radius\":{r},\"samples\":{},\"changed\":{changed},\"chosen\":{},\"site\":{selected:?}}}",
        order.len(),
        order[0]
    );
}
