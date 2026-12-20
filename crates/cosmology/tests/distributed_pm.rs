//! Regression checks for the same collective solver used by cosmology-box-mpi.
#[path = "../examples/pm_box/mod.rs"]
mod pm_box;
use cosmology::{
    ComovingParticle, ComovingSystem, DistributedPm, EntityId, FlatLambdaCdm, ParticleId,
    ParticleMesh,
};
use mhd_parallel::layout::LocalLayout;
use std::{fs, num::NonZeroUsize};

fn fixture() -> (FlatLambdaCdm, Vec<ComovingParticle>) {
    let b = FlatLambdaCdm::new(1.0, 0.3, 1.0).unwrap();
    let rows = (0..23)
        .map(|i| {
            let f = i as f64;
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(1, u64::MAX - 22 + i)),
                b.mean_density_today() * 8. / 23.,
                [2. - f / 31., (0.25 * f).cos(), -0.02 * f],
                [0.2, -0.1, 0.03 * f],
            )
            .unwrap()
        })
        .collect();
    (b, rows)
}

#[test]
fn same_force_and_kdk_bits_on_odd_and_even_grids() {
    let (b, p) = fixture();
    for (n, t) in [(7, 1), (8, 3)] {
        let l = LocalLayout(NonZeroUsize::new(t).unwrap());
        let mut reference =
            ComovingSystem::new(b, ParticleMesh::new(n, 2.).unwrap(), 0.25, p.clone()).unwrap();
        let mut state = DistributedPm::new(&l, b, n, 2., 0.25, p.clone()).unwrap();
        assert_eq!(state.global_count(), p.len());
        let bits = |q: [f64; 3]| q.map(f64::to_bits);
        for a in [0.25, 0.253, 0.26, 0.27] {
            if a > 0.25 {
                reference.step_to(a).unwrap();
                state.step_to(a).unwrap();
            }
            assert_eq!(state.scale_factor(), reference.scale_factor());
            assert_eq!(state.last_work().fft_lines, 12 * n * n);
            assert_eq!(state.particles().len(), p.len());
            assert_eq!(state.forces().len(), p.len());
            for (i, (x, y)) in reference
                .particles()
                .iter()
                .zip(state.particles())
                .enumerate()
            {
                assert_eq!(x.id(), y.id());
                assert_eq!(x.mass().to_bits(), y.mass().to_bits());
                assert_eq!(bits(x.position()), bits(y.position()));
                assert_eq!(bits(x.canonical_momentum()), bits(y.canonical_momentum()));
                assert_eq!(bits(reference.forces()[i]), bits(state.forces()[i]));
            }
        }
        let before = (
            state.particles().to_vec(),
            state.forces().to_vec(),
            state.last_work(),
        );
        for a in [state.scale_factor(), 0., f64::NAN] {
            assert!(state.step_to(a).is_err());
            assert_eq!(state.particles(), before.0);
            assert_eq!(state.forces(), before.1);
            assert_eq!(state.last_work(), before.2);
            assert_eq!(state.scale_factor(), 0.27);
        }
    }
}

#[test]
fn invalid_global_order_or_mass_is_rejected() {
    let (b, mut p) = fixture();
    let l = LocalLayout(NonZeroUsize::MIN);
    let valid = |rows| DistributedPm::new(&l, b, 5, 2., 0.25, rows).is_ok();
    assert!(!valid(Vec::new()));
    p.swap(0, 1);
    assert!(!valid(p.clone()));
    p[0] = p[1];
    assert!(!valid(p.clone()));
    p.remove(0);
    assert!(!valid(p));
}

#[test]
fn restart_in_a_new_directory_keeps_every_endpoint_bit() {
    let (b, _) = fixture();
    let main = std::env::temp_dir().join(format!("openmhd-dm-restart-{}", std::process::id()));
    fs::create_dir(&main).unwrap();
    let text = format!(
        "id,mass,x,y,z,vx,vy,vz\n42,{:.17e},1.95,0.875,0.375,0.750000000000003,0.1,-0.2",
        b.mean_density_today() * 8.
    );
    fs::write(main.join("initial"), &text).unwrap();
    let l = LocalLayout(NonZeroUsize::MIN);
    let launch = |input: &str, a: &str, epochs: &str, dest: &str| {
        let path = |name: &str| main.join(name).into_os_string().into_string().unwrap();
        fs::write(main.join("epochs"), epochs).unwrap();
        pm_box::run(
            &l,
            &[
                path(input),
                "2".into(),
                "5".into(),
                "0.3".into(),
                "1".into(),
                "1".into(),
                a.into(),
                "0.01".into(),
                path("epochs"),
                path(dest),
            ],
        )
    };
    launch("initial", "0.25", "0.26 0.27", "full").unwrap();
    launch("full/particles-0001.csv", "0.26", "0.27", "resume").unwrap();
    assert!(launch("full/particles-0001.csv", "0.25", "0.27", "bad").is_err());
    assert!(!main.join("bad").exists());
    for (i, j) in [(1, 0), (2, 1)] {
        let read = |d: &str, index: usize| {
            fs::read(main.join(d).join(format!("particles-{index:04}.csv"))).unwrap()
        };
        assert_eq!(read("full", i), read("resume", j));
    }
    fs::remove_dir_all(main).unwrap();
}
