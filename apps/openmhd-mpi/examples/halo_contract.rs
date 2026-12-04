//! Collective regression controls. Run each selector under a real MPI launcher.
use mhd_parallel::{RankTeam, halo::HaloPlan, layout::Layout};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::num::NonZeroUsize;

fn check_owned_root(layout: &MpiLayout<'_>, selector: &str) -> Result<(), String> {
    let rank = layout.rank();
    let owners = [2, 0, 1, 0];
    let local: &[usize] = match rank {
        0 => &[1, 3],
        1 if selector == "owned-root-misowned" => &[0, 2],
        1 => &[2],
        2 if selector == "owned-root-missing" => &[],
        2 => &[0],
        3 if selector == "owned-root-invalid" => &[2, 2],
        _ => &[],
    };
    let count = owners.len() + usize::from(rank == 3 && selector == "owned-root-count");
    let packets = layout.owned_packets_to_root(count, local, (rank == 0).then_some(&owners), |i| {
        if selector == "owned-root-producer-error" && i == 2 {
            return Err("failed local packet".into());
        }
        Ok(vec![i as u8; i])
    });
    if selector == "owned-root-packets" {
        let expected = (rank == 0).then(|| (0..owners.len()).map(|i| vec![i as u8; i]).collect());
        if packets? != expected {
            return Err("incorrect rank-local packet order or destination".into());
        }
        let empty = layout.owned_packets_to_root(0, &[], (rank == 0).then_some(&[]), |_| {
            Err("empty packet batch called a producer".into())
        })?;
        if empty == (rank == 0).then(Vec::new) {
            return Ok(());
        }
        return Err("incorrect empty rank-local packet batch".into());
    }

    let expected = match (selector, rank) {
        ("owned-root-misowned", 0) => "duplicate or misowned MPI row",
        ("owned-root-missing", 0) => "missing MPI row",
        ("owned-root-producer-error", 0) => "failed local packet",
        ("owned-root-invalid", 3) => "invalid rank-local packet ownership",
        _ => "MPI ranks disagree",
    };
    match packets {
        Err(err) if err.contains(expected) => Ok(()),
        other => Err(format!("expected {expected}, got {other:?}")),
    }
}

fn check(layout: &MpiLayout<'_>, selector: &str) -> Result<(), String> {
    let rank = layout.rank();
    let size = layout.ranks().get();
    if size < 4 {
        return Err("contract fixture requires at least four ranks".into());
    }
    if selector.starts_with("owned-root-") {
        return check_owned_root(layout, selector);
    }
    if matches!(selector, "root-scatter" | "root-scatter-error") {
        let packet = |target| vec![target as u8; target];
        let received = layout.packet_from_root(|| {
            assert_eq!(rank, 0, "root preparation ran on a worker");
            let count = if selector == "root-scatter" {
                size
            } else {
                size - 1
            };
            Ok((0..count).map(packet).collect())
        });
        if selector == "root-scatter" {
            return if received? == packet(rank) {
                Ok(())
            } else {
                Err("incorrect root scatter payload".into())
            };
        }
        let expected = if rank == 0 {
            "expected one root packet"
        } else {
            "MPI root could not prepare"
        };
        return match received {
            Err(error) if error.contains(expected) => Ok(()),
            other => Err(format!("expected {expected}, got {other:?}")),
        };
    }
    if matches!(selector, "root-packets" | "root-packet-error") {
        let owners = [2, 0, 1, 0];
        let packets = layout.packets_to_root(&owners, |i| {
            if owners[i] != rank {
                return Err("wrong packet producer".into());
            }
            if selector == "root-packet-error" && i == 2 {
                return Err("failed owner packet".into());
            }
            Ok(vec![i as u8; i])
        });
        if selector == "root-packet-error" {
            let expected = if rank == 0 {
                "failed owner packet"
            } else {
                "MPI ranks disagree"
            };
            return match packets {
                Err(err) if err.contains(expected) => Ok(()),
                other => Err(format!("expected {expected}, got {other:?}")),
            };
        }
        let expected = (rank == 0).then(|| (0..owners.len()).map(|i| vec![i as u8; i]).collect());
        return if packets? == expected {
            Ok(())
        } else {
            Err("incorrect root packet order or destination".into())
        };
    }
    // Rank 3 has no producers; row 3 has no consumers. Duplicate needs model images.
    let mut needs = vec![(0, 0), (0, 3), (0, 3), (1, 2), (2, 1), (2, 2)];
    if selector == "mismatch" && rank == 1 {
        needs.push((2, 3));
    }
    if selector == "range" {
        needs.push((0, size));
    }
    let owners = vec![2, 0, 1, 0];
    let plan = HaloPlan::new(owners.clone(), needs)?;
    let rows = layout.halo_rows("contract", &plan, |i| {
        if owners[i] != rank {
            return Err("wrong producer".into());
        }
        if selector == "producer-error" && (i == 1 || i == 2) {
            return Err(format!("failed owner {rank}"));
        }
        Ok([
            f64::from_bits(0x8000_0000_0000_0000),
            (i * 13 + rank) as f64,
        ])
    });
    let expected_error = match selector {
        "mismatch" => Some("MPI ranks disagree"),
        "range" => Some("outside communicator"),
        "producer-error" => Some("contract row 1: failed owner 0"),
        "routing" => None,
        _ => return Err("unknown contract selector".into()),
    };
    if let Some(expected) = expected_error {
        return match rows {
            Err(err) if err.contains(expected) => Ok(()),
            other => Err(format!("expected {expected}, got {other:?}")),
        };
    }
    let expected: &[usize] = match rank {
        0 => &[0],
        1 => &[2],
        2 => &[1, 2],
        3 => &[0],
        _ => &[],
    };
    let rows = rows?;
    if !rows.keys().copied().eq(expected.iter().copied()) {
        return Err("incorrect delivered keys".into());
    }
    for &i in expected {
        if rows[&i].map(f64::to_bits)
            != [(-0.0f64).to_bits(), ((i * 13 + owners[i]) as f64).to_bits()]
        {
            return Err("incorrect delivered words".into());
        }
    }
    let empty = HaloPlan::new(Vec::new(), [])?;
    if !layout
        .halo_rows::<1, _>("empty", &empty, |_| Err("empty producer ran".into()))?
        .is_empty()
    {
        return Err("empty exchange returned data".into());
    }
    Ok(())
}

fn main() {
    let (universe, support) =
        mpi::initialize_with_threading(Threading::Funneled).expect("MPI init");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [mode, selector] = args.as_slice() else {
        world.abort(2)
    };
    let layout = MpiLayout::new(
        &world,
        RankTeam::new(NonZeroUsize::MIN).expect("rank team"),
        mode == "sparse",
    );
    if let Err(e) = check(&layout, selector) {
        eprintln!("{e}");
        world.abort(1);
    }
    for r in 0..world.size() {
        if r == world.rank() {
            println!("verified {selector} {mode} rank={r}");
            layout.report_halos();
        }
        world.barrier();
    }
}
