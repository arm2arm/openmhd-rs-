//! Live diagnostic only. Retain the three-dimensional fixed gas grid,
//! but replace gravity in both kicks with the exact layer model.
use super::{Catalogue, Layer, MEAN, ParticleMesh, Point, coupled};
use coupled::{Execution, Field, Gravity};
use mhd_vector_pot::moving3::{FaceReconstruction3, PeriodicMhd3, Result, StepReport3};
use std::path::PathBuf;

#[path = "face_audit.rs"]
mod face_audit;
#[path = "viscosity.rs"]
mod viscosity;
use viscosity::common;

enum Trial {
    Audit(PathBuf),
    Viscosity(PathBuf),
    Common(common::Ledger),
}

impl Trial {
    fn parse(args: &[String]) -> Result<(Option<Self>, &[String])> {
        let (ledger, path, rest) = match args {
            [flag, mode, path, rest @ ..] if flag == "--common-viscosity" => {
                (Some(mode.as_str()), path, rest)
            }
            [flag, path, rest @ ..]
                if matches!(flag.as_str(), "--audit-faces" | "--entropy-viscosity") =>
            {
                (None, path, rest)
            }
            _ => return Ok((None, args)),
        };
        // The paired audit also publishes restart.chk at the first stop.
        // Its atomic rename would replace a ledger with that name.
        let path = PathBuf::from(path);
        let extension = path.extension().unwrap_or_default();
        if path.file_name().is_none() || extension.eq_ignore_ascii_case("chk") {
            return Err("expected a fresh trial ledger distinct from checkpoints".into());
        }
        let trial = match ledger {
            Some(mode) => Self::Common(common::Ledger::new(mode, path)?),
            None if args[0] == "--audit-faces" => Self::Audit(path),
            None => Self::Viscosity(path),
        };
        Ok((Some(trial), rest))
    }
}

struct Slabs {
    trial: Option<Trial>,
    paired: bool,
    face: FaceReconstruction3,
    n: usize,
    eps: f64,
}

impl Slabs {
    fn catalogue(&self, list: &[Point]) -> Result<Catalogue> {
        let n = self.n;
        let cells = n.pow(3);
        if list.len() != 2 * cells {
            return Err("wrong number of plane carriers".into());
        }
        let mut mass = vec![0.; 2 * n];
        let mut x = Vec::with_capacity(2 * n);
        for (j, p) in list.iter().enumerate() {
            let i = (j / cells) * n + j % n;
            let position = p.position()[0];
            if j % cells < n {
                x.push(position);
            }
            let reference = &list[(j / cells) * cells + j % n];
            let dx = position - reference.position()[0];
            let [_, vy, vz] = p.canonical_momentum();
            if (dx - dx.round()).abs() > 1e-12
                || (p.mass() / reference.mass() - 1.).abs() > 1e-10
                || (j < cells
                    && (position - (j % n) as f64 / n as f64 - 0.5 / n as f64).abs() > 1e-12)
                || (p.canonical_momentum()[0] - reference.canonical_momentum()[0]).abs() > 1e-10
                || vy.abs().max(vz.abs()) > 1e-10
            {
                return Err("transverse symmetry lost in layer diagnostic".into());
            }
            mass[i] += p.mass();
        }
        if (mass.iter().sum::<f64>() - MEAN).abs() > 1e-12 {
            return Err("invalid mass in layer diagnostic".into());
        }
        Ok(Catalogue {
            n,
            eps: self.eps,
            x,
            mass,
        })
    }
}

impl Execution for Slabs {
    fn gravity(&self) -> Gravity {
        if self.paired {
            Gravity::PairedLayer
        } else {
            Gravity::Layer
        }
    }

    fn first_step_only(&self) -> bool {
        matches!(self.trial, Some(Trial::Viscosity(_)))
    }

    fn common_epoch(&self) -> Option<&dyn coupled::CommonEpoch> {
        match &self.trial {
            Some(Trial::Common(ledger)) => Some(ledger),
            _ => None,
        }
    }

    fn reconstruction(&self) -> FaceReconstruction3 {
        self.face
    }

    fn hydro(&self, gas: &mut PeriodicMhd3, dt: f64) -> Result<StepReport3> {
        match &self.trial {
            None => gas.step(dt),
            Some(Trial::Audit(path)) => face_audit::advance(path, self.n, self.face, gas, dt),
            Some(Trial::Viscosity(path)) if self.paired && self.eps == 1. / 16. => {
                viscosity::advance(path, self.n, self.face, gas, dt)
            }
            Some(Trial::Viscosity(_)) => Err("viscosity requires the paired layer control".into()),
            Some(Trial::Common(ledger)) => ledger.hydro(gas, dt),
        }
    }

    fn field(&self, _mesh: &ParticleMesh, list: &[Point]) -> Result<Field> {
        let c = self.catalogue(list)?;
        let n = self.n;
        let layer = Layer::new(self.eps, n);
        let g = layer.evaluate(&c.x, &c.mass, true);
        let phi: Vec<_> =
            c.x.iter()
                .enumerate()
                .map(|(i, &x)| layer.sample(&c, x, i < n))
                .collect();
        let faces: Vec<_> = (0..n)
            .map(|i| layer.sample(&c, (i + 1) as f64 / n as f64, false))
            .collect();
        let impulse: f64 = g.iter().zip(&c.mass).map(|(a, m)| a * m).sum();
        if impulse.abs() > 1e-10
            || (0..n).any(|i| {
                let predicted = (faces[(i + n - 1) % n] - faces[i]) * n as f64;
                (g[i] - predicted).abs() > 1e-10
            })
        {
            return Err("inconsistent layer impulse or face potential".into());
        }
        let energy = 0.5 * phi.iter().zip(&c.mass).map(|(v, m)| v * m).sum::<f64>();
        let index = |j: usize| (j / n.pow(3)) * n + j % n;
        Ok(Field {
            force: (0..list.len()).map(|j| [g[index(j)], 0., 0.]).collect(),
            potential: (0..list.len()).map(|j| phi[index(j)]).collect(),
            layer_faces: Some(faces),
            mesh: energy,
            self_term: 0.,
            tree: 0.,
            groups: 0,
            pair_count: 0,
        })
    }
}

/// Only this executable can read these checkpoints. Its CLI always
/// uses the same fixed-grid hydro, layer work and initial conditions.
pub(super) fn run(args: &[String]) -> Result<()> {
    let (face, args) = match args {
        [flag, rest @ ..] if flag == "--limited-linear" => {
            (FaceReconstruction3::LimitedLinear, rest)
        }
        _ => (FaceReconstruction3::CartesianDriftHlld, args),
    };
    let (paired, args) = match args {
        [flag, rest @ ..] if flag == "--paired-impulse" => (true, rest),
        _ => (false, args),
    };
    let (trial, args) = Trial::parse(args)?;
    let [side, steps, length, tail @ ..] = args else {
        return Err(
            "expected [--limited-linear] [--paired-impulse] [--audit-faces FILE | --entropy-viscosity FILE | --common-viscosity full|scaled FILE] SIDE STEPS EPS and optional segment or resume flags"
                .into(),
        );
    };
    let n: usize = side.parse()?;
    let count: usize = steps.parse()?;
    let eps: f64 = length.parse()?;
    // Extended clocks and 64³ are confined to the unrestartable
    // common-epoch trial. All earlier layer controls keep their limits.
    let supported = match &trial {
        Some(Trial::Common(ledger)) => {
            use coupled::CommonEpoch;
            paired && eps == 1. / 16. && ledger.last_step(n, count).is_some()
        }
        _ => {
            (matches!(n, 8 | 16) || (n == 32 && eps == 1. / 16.))
                && matches!(count, 192 | 384)
                && [1. / 8., 1. / 16., 1. / 32.].contains(&eps)
        }
    };
    if !supported {
        return Err("unsupported layer controls".into());
    }
    if matches!(trial, Some(Trial::Viscosity(_) | Trial::Audit(_)))
        && (!paired || eps != 1. / 16. || tail != ["--stop-at-step", "1"])
    {
        return Err("layer trial requires the paired first step at epsilon 1/16".into());
    }
    // The setup still allocates the same PM plan as the comparison.
    // Slabs::field never evaluates that plan or an octree.
    let mut input = [
        "crossing",
        side,
        "64",
        steps,
        "0",
        "--softening",
        length,
        "--face-work",
    ]
    .map(str::to_owned)
    .to_vec();
    input.extend_from_slice(tail);
    coupled::run(
        &input,
        &Slabs {
            trial,
            n,
            eps,
            face,
            paired,
        },
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use cosmology::{EntityId, ParticleId};

    #[test]
    fn trial_ledgers_reject_checkpoint_paths() -> Result<()> {
        for flag in ["--audit-faces", "--entropy-viscosity"] {
            for path in ["restart.chk", "./restart.CHK", "dir/end.chk", ""] {
                let args = [flag, path, "8"].map(str::to_owned);
                assert!(Trial::parse(&args).is_err(), "{flag} {path}");
            }
            let args = [flag, "restart.chk.flux", "8"].map(str::to_owned);
            let (trial, rest) = Trial::parse(&args)?;
            assert_eq!(rest, ["8"]);
            let path = match trial.unwrap() {
                Trial::Audit(path) if flag == "--audit-faces" => path,
                Trial::Viscosity(path) if flag == "--entropy-viscosity" => path,
                _ => panic!("wrong ledger for {flag}"),
            };
            assert_eq!(path, PathBuf::from("restart.chk.flux"));
        }
        Ok(())
    }

    #[test]
    fn paired_impulse_preserves_transport_and_seals_the_restart() -> Result<()> {
        use std::{collections::BTreeMap, fs};
        let root = std::env::temp_dir().join(format!("c2-layer-pair-{}", std::process::id()));
        fs::create_dir(&root)?;
        let run = |paired, label: &str, stop: &str, resume: Option<&str>| -> Result<String> {
            let model = Slabs {
                trial: None,
                paired,
                face: FaceReconstruction3::CartesianDriftHlld,
                n: 8,
                eps: 1. / 16.,
            };
            let mut args = [
                "crossing",
                "8",
                "64",
                "192",
                "0",
                "--face-work",
                "--stop-at-step",
                stop,
            ]
            .map(str::to_owned)
            .to_vec();
            if let Some(from) = resume {
                let file = root.join(from).join("restart.chk");
                args.extend([
                    "resume".to_owned(),
                    file.to_str().ok_or("invalid path")?.to_owned(),
                ]);
            }
            let directory = root.join(label);
            fs::create_dir(&directory)?;
            let mut trace = Vec::new();
            coupled::run_in(&args, &model, &directory, &mut trace)?;
            Ok(String::from_utf8(trace)?)
        };
        let row = |trace: &str| -> BTreeMap<String, f64> {
            let mut lines = trace.lines();
            let header = lines.next().unwrap();
            let data = lines.nth(1).unwrap();
            header
                .split(',')
                .map(str::to_owned)
                .zip(data.split(',').map(|v| v.parse().unwrap()))
                .collect()
        };
        let old = row(&run(false, "old", "1", None)?);
        // Even in this same executable a TreePM reader must reject the layer image.
        let args = ["crossing", "8", "64", "192", "0", "--face-work"].map(str::to_owned);
        let (tree, _) = coupled::Setup::parse(&args)?;
        let bytes = fs::read(root.join("old/restart.chk"))?;
        let err = coupled::State::restore(tree, &bytes)
            .err()
            .expect("TreePM accepted an unpaired layer checkpoint");
        assert!(
            err.to_string()
                .contains("wrong coupled checkpoint protocol")
        );
        let new = row(&run(true, "new", "1", None)?);
        assert!(!old.contains_key("impulse_change_l1"));
        for key in [
            "a",
            "gas_energy",
            "gas_work",
            "face_work",
            "mass_transport",
            "dm_kinetic",
            "layer_energy",
        ] {
            assert_eq!(old[key], new[key], "{key}");
        }
        for i in 0..8 {
            for name in ["rho", "dm_x", "dm_q"] {
                let key = format!("{name}_{i}");
                assert_eq!(old[&key], new[&key], "{key}");
            }
        }
        assert!(new["impulse_change_l1"] > 0. && new["original_heat_l1"] > 1e-14);
        assert!(new["corrected_heat_l1"] < 1e-14 && new["impulse_imbalance_l1"] < 1e-14);
        assert!(new["momentum"] < 1e-10 && new["min_p"] > 0.);
        assert!((new["gas_work"] - new["face_work"]).abs() < 1e-11);
        for (paired, from) in [(true, "old"), (false, "new")] {
            let err = run(paired, &format!("reject-{from}"), "2", Some(from)).unwrap_err();
            assert!(
                err.to_string()
                    .contains("wrong coupled checkpoint protocol")
            );
        }
        let full = run(true, "full", "2", None)?;
        let replay = run(true, "replay", "2", Some("new"))?;
        assert_eq!(full.lines().last(), replay.lines().last());
        assert_eq!(
            fs::read(root.join("full/restart.chk"))?,
            fs::read(root.join("replay/restart.chk"))?
        );
        fs::remove_dir_all(&root)?;
        println!(
            "PAIRED {} {} {} {} {} {}",
            new["original_heat_l1"],
            new["corrected_heat_l1"],
            new["closing_impulse_l1"],
            new["impulse_change_l1"],
            new["impulse_imbalance_l1"],
            new["min_p"]
        );
        Ok(())
    }

    #[test]
    fn only_a_transversely_uniform_catalogue_can_use_layer_gravity() -> Result<()> {
        let model = Slabs {
            trial: None,
            paired: false,
            face: FaceReconstruction3::CartesianDriftHlld,
            n: 8,
            eps: 1. / 16.,
        };
        let count = model.n.pow(3);
        let mut list = Vec::new();
        for j in 0..2 * count {
            let x = ((j % 8) as f64 + if j < count { 0.5 } else { 0. }) / 8.;
            list.push(Point::from_canonical_momentum(
                ParticleId::new(EntityId::new(1 + (j / count) as u64, (j % count) as u64)),
                MEAN / (2 * count) as f64,
                [x, 0., 0.],
                [0.; 3],
            )?);
        }
        let mesh = ParticleMesh::gaussian_split_tsc(64, 1., model.eps)?;
        let f = model.field(&mesh, &list)?;
        assert!(
            f.force
                .iter()
                .all(|v| v[0].abs() < 1e-10 && v[1..] == [0., 0.])
        );
        let p = &list[count + 8];
        list[count + 8] =
            Point::from_canonical_momentum(p.id(), p.mass(), [0.01, 0., 0.], [0.; 3])?;
        assert!(model.field(&mesh, &list).is_err());
        Ok(())
    }
}
