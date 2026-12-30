use super::*;
use mhd_parallel::peers::local;

// Independent oracle. Walk the full, ordered list once. Each logical
// rank sees only its incident edges with compacted endpoint indices.
#[test]
fn all_five_vertex_subgraphs_match_the_serial_scan() {
    const CUTS: [usize; 5] = [0, 2, 2, 3, 5];
    let mut list = Vec::new();
    for i in 0..5 {
        for j in i + 1..5 {
            list.push((i, j));
        }
    }
    let counts = local::run(4, |rank| {
        let p = current().unwrap();
        let own = CUTS[rank]..CUTS[rank + 1];
        let mut trials = 0;
        for mask in 0..1_usize << list.len() {
            let mut selected: Vec<_> = list
                .iter()
                .copied()
                .enumerate()
                .filter_map(|(i, e)| (mask & (1 << i) != 0).then_some(e))
                .collect();
            let incident = |&(a, b): &(usize, usize)| own.contains(&a) || own.contains(&b);
            let halo = selected
                .iter()
                .filter(|e| incident(e))
                .flat_map(|&(a, b)| [a as u32, b as u32])
                .collect();
            let part = Part::new(&*p, &CUTS, halo).unwrap();
            for order in 0..3 {
                match order {
                    1 => selected.reverse(),
                    2 => selected.sort_by_key(|&(a, b)| (13 * a + 7 * b) % 17),
                    _ => {}
                }
                let mut expected = [None; 5];
                for &(a, b) in &selected {
                    if expected[a].is_none() && expected[b].is_none() {
                        expected[a] = Some(b);
                        expected[b] = Some(a);
                    }
                }
                let edges = selected
                    .iter()
                    .filter(|e| incident(e))
                    .map(|&(a, b)| {
                        let i = part.place(a).unwrap();
                        let j = part.place(b).unwrap();
                        if (a + b + order) % 2 == 0 {
                            (i, 1, j)
                        } else {
                            (j, 1, i)
                        }
                    })
                    .collect();
                let result = matching(&*p, &part, edges).unwrap();
                let global: Vec<_> = result
                    .into_iter()
                    .map(|mate| mate.map(|k| part.name(k)))
                    .collect();
                assert_eq!(global, expected[own.clone()], "mask={mask}, order={order}");
                trials += 1;
            }
        }
        trials
    });
    assert_eq!(counts, vec![3072; 4]);
    println!("1024 graphs, three orders, four owners including one empty");
}

#[test]
fn only_live_invalid_costs_abort_as_in_serial() {
    use tests::{UNITS, mesh, wind};
    let base = mesh();
    let names: Vec<_> = (0..base.len() as u64).collect();
    for first in [0, 1] {
        let active = [(0, 2e30), (1, 2e30)];
        let active = &active[first..];
        // 2 is adjacent to 1, not 0. When 0 initiates, 1 is taken
        // before any edge incident on 2 must be costed.
        let mut full = mesh();
        full.cells[2].mass = 1e280;
        let mut all = wind(full.len());
        let reference = all.apply_at(&mut full, &names, active, StellarSources::original(), UNITS);
        assert_eq!(reference.is_err(), first == 1);
        let done = local::run(2, |_| {
            let mut gas = base.divide().unwrap();
            for i in 0..gas.len() {
                if gas.name(i) == 2 {
                    gas.cells[i].mass = 1e280;
                }
            }
            let mut state = wind(gas.own().len());
            let local: Vec<_> = active
                .iter()
                .filter_map(|&(id, kg)| {
                    let i = gas.part()?.place(id)?;
                    gas.own().contains(&i).then_some((i, kg))
                })
                .collect();
            let result = apply(&mut gas, &mut state, &local, UNITS);
            assert_eq!(result.is_err(), reference.is_err());
            assert_eq!(state.launched.events, all.launched.events);
            for i in gas.own() {
                assert_eq!(gas.cells[i], full.cells[gas.name(i)]);
            }
            state.launched.events
        });
        assert_eq!(done, vec![u64::from(first == 0); 2]);
    }
}
