use super::*;
use galaxy_types::EntityId;
use mhd_parallel::layout::LocalLayout;

pub(super) fn fixture(side: usize) -> (Domain3, Vec<Generator3>) {
    let domain = Domain3 {
        anchor: [-1., 2., 0.],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let sites = (0..side.pow(3))
        .map(|i| {
            let p = [i % side, (i / side) % side, i / side / side];
            Generator3 {
                id: CellId::new(EntityId::new(89, i as u64)),
                position: std::array::from_fn(|j| {
                    domain.anchor[j] + (p[j] as f64 + 0.5) / side as f64
                }),
                winding: Image3([0, i as i64 % 3 - 1, -1]),
            }
        })
        .collect();
    (domain, sites)
}

#[test]
fn discovery_preserves_periodic_contacts_and_omits_distant_sites() -> Wire<()> {
    let (domain, sites) = fixture(8);
    let grid = mesh(Grid::new(domain, 8))?;
    let dir: Vec<_> = sites
        .iter()
        .enumerate()
        .map(|(i, g)| (g.id, usize::from(i != 0)))
        .collect();
    let dir = Directory::Pairs(&dir);
    let local = [&sites[..1], &sites[1..], &sites[..0]];
    let packets = local
        .iter()
        .enumerate()
        .map(|(r, group)| grid.announce(&[1; 32], r, group))
        .collect::<Wire<Vec<_>>>()?;
    let cover = grid.decode(&[1; 32], dir, &packets)?.unwrap();
    let routes: Vec<_> = (0..3).map(|r| cover.routes(dir, r, 3, grid.size)).collect();
    let send = (0..3)
        .map(|r| cover.outgoing(r, dir, local[r], &routes[r]))
        .collect::<Wire<Vec<_>>>()?;
    for rank in 0..3 {
        let cut = Cut {
            domain,
            dir,
            local: local[rank],
            rank,
        };
        let incoming: Vec<_> = send.iter().map(|s| s[rank].clone()).collect();
        let data = cut.collect(&grid, &cover, &routes[rank], &incoming)?;
        assert!(data.iter().all(|&(i, g)| sites[i] == g));
        if rank == 0 {
            assert!(data.len() < sites.len() / 2);
            // The opposite corner touches a single vertex of the
            // owner's lifted cell. Every axial and edge contact is needed too.
            for x in [7, 0, 1] {
                for y in [7, 0, 1] {
                    for z in [7, 0, 1] {
                        assert!(data.iter().any(|&(i, _)| i == x + 8 * y + 64 * z));
                    }
                }
            }
        } else if rank == 2 {
            assert!(data.is_empty())
        }
    }
    Ok(())
}

#[test]
fn discovery_rejects_stale_damaged_and_misrouted_blocks() -> Wire<()> {
    let (domain, sites) = fixture(2);
    let grid = mesh(Grid::new(domain, 2))?;
    let dir: Vec<_> = sites
        .iter()
        .enumerate()
        .map(|(i, g)| (g.id, i / 4))
        .collect();
    let dir = Directory::Pairs(&dir);
    let packets = vec![
        grid.announce(&[2; 32], 0, &sites[..4])?,
        grid.announce(&[2; 32], 1, &sites[4..])?,
    ];
    assert!(grid.decode(&[0; 32], dir, &packets).is_err());
    let cover = grid.decode(&[2; 32], dir, &packets)?.unwrap();
    let first = cover.routes(dir, 0, 2, 2);
    let second = cover.routes(dir, 1, 2, 2);
    let sent = cover.outgoing(1, dir, &sites[4..], &second)?;
    let cut = Cut {
        domain,
        dir,
        rank: 0,
        local: &sites[..4],
    };
    let receive = |blob: Vec<u8>| cut.collect(&grid, &cover, &first, &[vec![], blob]);
    assert_eq!(receive(sent[0].clone())?.len(), 8);
    assert!(receive(vec![]).is_err());
    let mut broken = sent[0].clone();
    broken[33] ^= 1;
    assert!(receive(broken).is_err());
    let body = unseal(&sent[0], HALO)?;
    for index in [8, 40, 48, 56] {
        let mut bad = body.to_vec();
        bad[index] ^= 1;
        assert!(receive(seal(HALO, &bad)).is_err());
    }
    for value in [f64::NAN, -0.125] {
        let mut bad = body.to_vec();
        bad[64..72].copy_from_slice(&value.to_le_bytes());
        assert!(receive(seal(HALO, &bad)).is_err());
    }
    let fresh = grid.announce(&[2; 32], 1, &sites[4..])?;
    assert_eq!(packets[1], fresh);
    let mut moved = sites[4..].to_vec();
    moved[0].winding.0[1] += 1;
    let new = grid
        .decode(
            &[2; 32],
            dir,
            &[packets[0].clone(), grid.announce(&[2; 32], 1, &moved)?],
        )?
        .unwrap();
    assert!(
        cut.collect(&grid, &new, &first, &[vec![], sent[0].clone()])
            .is_err()
    );
    Ok(())
}

#[test]
fn discovery_coarsens_empty_bins_and_rejects_wrong_directory() -> Wire<()> {
    let (domain, mut sites) = fixture(2);
    let mut dir: Vec<_> = sites.iter().map(|g| (g.id, 0)).collect();
    let layout = LocalLayout(NonZeroUsize::MIN);
    sites[0].position[0] = -0.375;
    let found = HalfSpaceOracle3::discover_periodic_sites(domain, [3; 32], &dir, &sites, &layout)?;
    assert_eq!((found.bins_per_axis(), found.directory_rounds()), (1, 2));
    assert_eq!(found.sites().len(), 8);
    dir.swap(0, 1);
    assert!(
        HalfSpaceOracle3::discover_periodic_sites(domain, [3; 32], &dir, &sites, &layout).is_err()
    );
    dir.swap(0, 1);
    sites[1].position = sites[0].position;
    assert!(
        HalfSpaceOracle3::discover_periodic_sites(domain, [3; 32], &dir, &sites, &layout).is_err()
    );
    Ok(())
}

#[test]
fn borrowed_directories_preserve_cut_identity_and_every_halo_packet() -> Wire<()> {
    let (domain, sites) = fixture(4);
    let g = mesh(HalfSpaceOracle3::build(domain, &sites))?;
    let grid = mesh(Grid::new(domain, 4))?;
    let key = [29; 32];
    for n in [4, 96] {
        let owners: Vec<_> = (0..sites.len()).map(|i| (17 * i + 3) % n).collect();
        let pairs: Vec<_> = sites.iter().zip(&owners).map(|(s, &r)| (s.id, r)).collect();
        let dense = Directory::Pairs(&pairs);
        let mut old = Encoder::new();
        old.u64(DIRECTORY);
        old.bytes(&key);
        old.floats(&domain.anchor);
        old.floats(&domain.width);
        let mut local = vec![vec![]; n];
        for (&site, &rank) in sites.iter().zip(&owners) {
            old.u64(site.id.entity().namespace());
            old.u64(site.id.entity().counter());
            old.usize(rank);
            local[rank].push(site);
        }
        let epoch = digest(&[&old.finish()]);
        let packets = local
            .iter()
            .enumerate()
            .map(|(i, l)| grid.announce(&epoch, i, l))
            .collect::<Wire<Vec<_>>>()?;
        let cover = grid.decode(&epoch, dense, &packets)?.unwrap();
        for dir in [
            Directory::Drift(&sites, &owners),
            Directory::Accepted(g.cells(), &owners),
        ] {
            assert_eq!(generation(domain, &key, dir), epoch);
            let replay = grid.decode(&epoch, dir, &packets)?.unwrap();
            assert_eq!(replay.tags, cover.tags);
            for (rank, rows) in local.iter().enumerate() {
                valid_local(domain, dir, rows, rank, n)?;
                let a = cover.routes(dense, rank, n, grid.size);
                let b = replay.routes(dir, rank, n, grid.size);
                assert_eq!(a.send, b.send);
                assert_eq!(a.receive, b.receive);
                assert_eq!(
                    cover.outgoing(rank, dense, rows, &a)?,
                    replay.outgoing(rank, dir, rows, &b)?
                );
            }
        }
    }
    Ok(())
}

#[test]
fn borrowed_directories_reject_misaligned_cuts_and_wrong_local_rows() -> Wire<()> {
    let (domain, mut sites) = fixture(2);
    let g = mesh(HalfSpaceOracle3::build(domain, &sites))?;
    let wrong = [0, 0, 0, 0, 0, 0, 0, 1];
    let all = [0; 8];
    let layout = LocalLayout(NonZeroUsize::MIN);
    for owners in [&all[..7], &[0; 9][..], &wrong[..]] {
        assert!(
            HalfSpaceOracle3::drift_index(domain, [0; 32], &sites, owners, &sites, &layout, true)
                .is_err()
        );
        assert!(valid_local(domain, Directory::Accepted(g.cells(), owners), &sites, 0, 1).is_err());
    }
    assert!(
        valid_local(
            domain,
            Directory::Accepted(g.cells(), &all),
            &sites[..7],
            0,
            1
        )
        .is_err()
    );
    sites.swap(0, 1);
    assert!(valid_local(domain, Directory::Drift(&sites, &all), &sites, 0, 1).is_err());
    assert!(valid_local(domain, Directory::Accepted(g.cells(), &all), &sites, 0, 1).is_err());
    Ok(())
}
