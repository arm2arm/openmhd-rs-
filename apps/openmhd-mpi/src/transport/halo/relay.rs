//! Index the two sends once per graph, outside the Krylov iteration.
//! A forwarder is always a receiver, so forwarding needs no extra row.
use super::*;

pub(super) struct Lists {
    pub send: Vec<Vec<usize>>,
    pub recv: Vec<Vec<Option<usize>>>,
}

impl Lists {
    pub fn new(size: usize) -> Self {
        Self {
            send: vec![Vec::new(); size],
            recv: vec![Vec::new(); size],
        }
    }
}

pub(super) struct Routing {
    pub first: Lists,
    pub next: Option<Lists>,
    // Expected direct and minimum remotes (producer), and actual
    // remote deliveries (subscriber), in rows per invocation.
    pub direct: usize,
    pub unique: usize,
    pub incoming: usize,
}

impl Routing {
    pub fn new(size: usize) -> Self {
        Self {
            first: Lists::new(size),
            next: None,
            direct: 0,
            unique: 0,
            incoming: 0,
        }
    }

    pub fn vectors(plan: &HaloPlan, rank: usize, group: &[usize], forward: bool) -> Self {
        let home = group[rank];
        let mut routing = Self::new(group.len());
        let mut members = vec![0; group.len()];
        let mut count = 0;
        for (i, &id) in group.iter().enumerate() {
            if id == home {
                members[i] = count;
                count += 1;
            }
        }
        let mut peers = Vec::new();
        let mut local = 0;
        let mut dest = 0;
        for (row, &owner) in plan.owners().iter().enumerate() {
            let mine = owner == rank;
            let wanted = plan.wanted(row, rank);
            if mine {
                peers.clear();
                for &peer in plan.receivers(row) {
                    if group[peer] != home {
                        peers.push(peer);
                    } else if peer != rank {
                        routing.first.send[peer].push(local);
                    }
                }
                // Rotate over the actual subscribers in each remote
                // domain. Keep a canonical order even with interleaved hosts.
                peers.sort_unstable_by_key(|&p| (group[p], p));
                routing.direct += peers.len();
                for targets in peers.chunk_by(|&a, &b| group[a] == group[b]) {
                    routing.unique += 1;
                    if forward {
                        routing.first.send[targets[row % targets.len()]].push(local);
                    } else {
                        for &peer in targets {
                            routing.first.send[peer].push(local);
                        }
                    }
                }
                local += 1;
            } else if group[owner] == home || !forward {
                if wanted {
                    routing.first.recv[owner].push(Some(dest));
                }
            } else {
                // All participants of this local communicator must
                // enter its second exchange, even without subscriptions.
                peers.clear();
                peers.extend(
                    plan.receivers(row)
                        .iter()
                        .copied()
                        .filter(|&p| group[p] == home),
                );
                if peers.len() > 1 && routing.next.is_none() {
                    routing.next = Some(Lists::new(count));
                }
                if wanted {
                    let relay = peers[row % peers.len()];
                    if rank == relay {
                        routing.first.recv[owner].push(Some(dest));
                        if let Some(next) = &mut routing.next {
                            for &peer in &peers {
                                if peer != rank {
                                    next.send[members[peer]].push(dest);
                                }
                            }
                        }
                    } else {
                        routing.next.as_mut().expect("multiple receivers").recv[members[relay]]
                            .push(Some(dest));
                    }
                }
            }
            dest += usize::from(wanted);
        }
        routing.incoming = routing
            .first
            .recv
            .iter()
            .enumerate()
            .filter(|&(p, _)| group[p] != home)
            .map(|(_, rows)| rows.len())
            .sum();
        routing
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::BTreeSet;

    #[test]
    fn interleaved_domains_preserve_order_and_send_once_to_each_remote_group() {
        let group = [0, 1, 1, 0, 4, 0, 1, 1];
        // Last rank participates in the relay communicator but never
        // produces, consumes or forwards a row.
        let owners = [1, 4, 0, 2, 2, 0, 4, 6, 6];
        let needs = [
            vec![0, 3, 4, 5, 6],
            vec![0, 3, 1, 2, 6, 4, 4],
            vec![],
            vec![5, 0, 3],
            vec![2],
            vec![3, 4, 2, 1],
            vec![1, 2, 3, 6],
            vec![1, 5, 3],
            vec![4],
        ];
        let plan = HaloPlan::new(
            owners.to_vec(),
            needs
                .iter()
                .enumerate()
                .flat_map(|(i, peers)| peers.iter().map(move |&p| (i, p))),
        )
        .unwrap();
        let direct: usize = (0..owners.len())
            .map(|i| {
                plan.receivers(i)
                    .iter()
                    .filter(|&&p| group[p] != group[owners[i]])
                    .count()
            })
            .sum();
        let unique: usize = (0..owners.len())
            .map(|i| {
                plan.receivers(i)
                    .iter()
                    .map(|&p| group[p])
                    .filter(|&id| id != group[owners[i]])
                    .collect::<BTreeSet<_>>()
                    .len()
            })
            .sum();
        assert!(unique < direct);
        for forward in [true, false] {
            let routes: Vec<_> = (0..group.len())
                .map(|p| Routing::vectors(&plan, p, &group, forward))
                .collect();
            assert_eq!(routes.iter().map(|r| r.direct).sum::<usize>(), direct);
            assert_eq!(routes.iter().map(|r| r.unique).sum::<usize>(), unique);
            assert_eq!(
                routes.iter().map(|r| r.incoming).sum::<usize>(),
                if forward { unique } else { direct }
            );
            assert_eq!(routes[7].next.is_some(), forward);
            assert!(routes[4].next.is_none());
            let mut rows: Vec<_> = routes
                .iter()
                .enumerate()
                .map(|(p, _)| {
                    (0..owners.len())
                        .filter(|&i| plan.wanted(i, p))
                        .map(|i| (owners[i] == p).then_some(i))
                        .collect::<Vec<_>>()
                })
                .collect();
            let members = |p: usize| {
                (0..group.len())
                    .filter(|&q| group[p] == group[q])
                    .collect::<Vec<_>>()
            };
            for pass in 0..2 {
                let input = rows.clone();
                for (p, r) in routes.iter().enumerate() {
                    let peers = if pass == 0 {
                        (0..group.len()).collect()
                    } else {
                        members(p)
                    };
                    let lists = |j: usize| {
                        if pass == 0 {
                            Some(&routes[j].first)
                        } else {
                            routes[j].next.as_ref()
                        }
                    };
                    let Some(source) = lists(p) else { continue };
                    let sender = peers.iter().position(|&q| q == p).unwrap();
                    for (&peer, send) in peers.iter().zip(&source.send) {
                        let recv = &lists(peer).unwrap().recv[sender];
                        assert_eq!(send.len(), recv.len());
                        for (&src, dst) in send.iter().zip(recv) {
                            let row = if pass == 0 {
                                (0..owners.len())
                                    .filter(|&i| owners[i] == p)
                                    .nth(src)
                                    .unwrap()
                            } else {
                                input[p][src].unwrap()
                            };
                            assert!(rows[peer][dst.unwrap()].replace(row).is_none());
                        }
                    }
                    assert_eq!(r.first.recv.len(), group.len());
                }
            }
            for (p, delivered) in rows.iter().enumerate() {
                assert!(
                    delivered
                        .iter()
                        .copied()
                        .eq((0..owners.len()).filter(|&i| plan.wanted(i, p)).map(Some))
                );
            }
        }
    }
}
