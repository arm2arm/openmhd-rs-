//! Compare owner-local dyadic steps against the serial solver, including
//! a weighted redistribution while slower cells have outstanding flux.
#[path = "../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs"]
mod fixture;
#[path = "moving_owners/ordered.rs"]
mod ordered;
#[path = "moving_owners/scaling.rs"]
mod scaling;

use mhd_parallel::{RankTeam, layout::Layout, partition::Curve};
use mhd_vector_pot::moving3::{
    ParentAssembly3, Result,
    local_steps::{BalancePolicy3, DistributedMovingSteps3, Migration3, MovingSteps3},
};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{
    fmt::Write as _,
    fs,
    io::Write,
    num::NonZeroUsize,
    time::{Duration, Instant},
};

enum Driver<'a, const LOCAL: bool> {
    Serial(Box<MovingSteps3>),
    Parallel(Box<DistributedMovingSteps3<'a, MpiLayout<'a>, LOCAL>>),
}

fn peak_kib() -> Option<u64> {
    let status = fs::read_to_string("/proc/self/status").ok()?;
    let line = status.lines().find(|line| line.starts_with("VmHWM:"))?;
    line.split_whitespace().nth(1)?.parse().ok()
}

impl<'a, const LOCAL: bool> Driver<'a, LOCAL> {
    fn parallel(run: DistributedMovingSteps3<'a, MpiLayout<'a>>) -> Result<Self> {
        Ok(Self::Parallel(Box::new(
            run.with_owner_rollback::<LOCAL>()?,
        )))
    }
}

fn segment(layout: Option<&MpiLayout<'_>>, args: &[String]) -> Result<()> {
    if args.iter().any(|a| a == "--owner-rollback") {
        run_segment::<true>(layout, args)
    } else {
        run_segment::<false>(layout, args)
    }
}

fn run_segment<const LOCAL: bool>(layout: Option<&MpiLayout<'_>>, args: &[String]) -> Result<()> {
    if let Some(l) = layout {
        l.agree(args.join("\0").as_bytes())?;
    }
    let scaling = args.first().is_some_and(|a| a == "--scaling");
    let args = if scaling { &args[1..] } else { args };
    // All geometry modes retain the assembly policy's commit weights.
    let peers = args.first().is_some_and(|a| a == "--peers");
    let potential = peers || args.first().is_some_and(|a| a == "--potential");
    let local_linear = potential || args.first().is_some_and(|a| a == "--linear");
    let local_fits = args.first().is_some_and(|a| a == "--fits");
    let (args, clip, window_owners) = match args {
        [flag, rest @ ..] if flag == "--clip" => (rest, true, false),
        [flag, rest @ ..]
            if matches!(
                flag.as_str(),
                "--window" | "--fits" | "--linear" | "--potential" | "--peers"
            ) =>
        {
            (rest, true, true)
        }
        _ => (args, false, false),
    };
    let sync_rows = args.first().is_some_and(|s| s == "--sync-rows");
    if sync_rows && !potential {
        return Err("--sync-rows requires --potential".into());
    }
    let args = if sync_rows { &args[1..] } else { args };
    let compact_lloyd = args.first().is_some_and(|s| s == "--compact-lloyd");
    if compact_lloyd && !sync_rows {
        return Err("--compact-lloyd requires --potential --sync-rows".into());
    }
    let args = if compact_lloyd { &args[1..] } else { args };
    let owner_proofs = args.first().is_some_and(|s| s == "--owner-proofs");
    if owner_proofs && !compact_lloyd {
        return Err("--owner-proofs requires --compact-lloyd".into());
    }
    let args = if owner_proofs { &args[1..] } else { args };
    let local_lloyd = args.first().is_some_and(|s| s == "--local-lloyd");
    if local_lloyd && !owner_proofs {
        return Err("--local-lloyd requires --owner-proofs".into());
    }
    let args = if local_lloyd { &args[1..] } else { args };
    let local_sweeps = args.first().is_some_and(|s| s == "--local-sweeps");
    if local_sweeps && !(peers && local_lloyd) {
        return Err("--local-sweeps requires --peers and --local-lloyd".into());
    }
    let args = if local_sweeps { &args[1..] } else { args };
    let incident_supports = args.first().is_some_and(|s| s == "--incident-supports");
    if incident_supports && !local_sweeps {
        return Err("--incident-supports requires --local-sweeps".into());
    }
    let args = if incident_supports { &args[1..] } else { args };
    let owner_columns = args.first().is_some_and(|s| s == "--owner-columns");
    if owner_columns && !incident_supports {
        return Err("--owner-columns requires --incident-supports".into());
    }
    let args = if owner_columns { &args[1..] } else { args };
    let owner_lloyd = args.first().is_some_and(|s| s == "--owner-lloyd");
    if owner_lloyd && !owner_columns {
        return Err("--owner-lloyd requires --owner-columns".into());
    }
    let args = if owner_lloyd { &args[1..] } else { args };
    let split_mean = args.first().is_some_and(|s| s == "--split-mean");
    if split_mean && !owner_lloyd {
        return Err("--split-mean requires --owner-lloyd".into());
    }
    let args = if split_mean { &args[1..] } else { args };
    let split_gas = args.first().is_some_and(|s| s == "--split-gas");
    if split_gas && !split_mean {
        return Err("--split-gas requires --split-mean".into());
    }
    let args = if split_gas { &args[1..] } else { args };
    let local_parent = args.first().is_some_and(|s| s == "--owner-rollback");
    if LOCAL != local_parent || (local_parent && !split_gas) {
        return Err("--owner-rollback requires --split-gas".into());
    }
    let args = if local_parent { &args[1..] } else { args };
    let lloyd_close = args.first().is_some_and(|s| s == "--lloyd-close");
    if lloyd_close && !local_parent {
        return Err("--lloyd-close needs owner rollback".into());
    }
    let args = if lloyd_close { &args[1..] } else { args };
    let incident_close = args.first().is_some_and(|s| s == "--incident-close");
    if incident_close && !lloyd_close {
        return Err("--incident-close needs --lloyd-close".into());
    }
    let args = if incident_close { &args[1..] } else { args };
    let replay_planes = args.first().is_some_and(|s| s == "--replay-planes");
    if replay_planes && !incident_close {
        return Err("--replay-planes needs --incident-close".into());
    }
    let args = if replay_planes { &args[1..] } else { args };
    let owner_parent = args.first().is_some_and(|s| s == "--owner-parent");
    if owner_parent && !replay_planes {
        return Err("--owner-parent needs --replay-planes".into());
    }
    let args = if owner_parent { &args[1..] } else { args };
    let stencil_open = args.first().is_some_and(|s| s == "--stencil-open");
    if stencil_open && !owner_parent {
        return Err("--stencil-open needs --owner-parent".into());
    }
    let args = if stencil_open { &args[1..] } else { args };
    let compact_columns = args.first().is_some_and(|s| s == "--compact-columns");
    if compact_columns && !stencil_open {
        return Err("--compact-columns needs --stencil-open".into());
    }
    let args = if compact_columns { &args[1..] } else { args };
    let writer_rates = args.first().is_some_and(|s| s == "--writer-rates");
    if writer_rates && !compact_columns {
        return Err("--writer-rates needs --compact-columns".into());
    }
    let args = if writer_rates { &args[1..] } else { args };
    let owner_gas = args.first().is_some_and(|s| s == "--owner-gas-close");
    if owner_gas && !writer_rates {
        return Err("--owner-gas-close needs --writer-rates".into());
    }
    let args = if owner_gas { &args[1..] } else { args };
    let close_matrix = args.first().is_some_and(|s| s == "--owner-close-matrix");
    if close_matrix && !owner_gas {
        return Err("--owner-close-matrix needs --owner-gas-close".into());
    }
    let args = if close_matrix { &args[1..] } else { args };
    let close_field = args.first().is_some_and(|s| s == "--owner-close-field");
    if close_field && !close_matrix {
        return Err("--owner-close-field needs --owner-close-matrix".into());
    }
    let args = if close_field { &args[1..] } else { args };
    let close_inputs = args.first().is_some_and(|s| s == "--owner-close-inputs");
    if close_inputs && !close_field {
        return Err("--owner-close-inputs needs --owner-close-field".into());
    }
    let args = if close_inputs { &args[1..] } else { args };
    let close_curl = args.first().is_some_and(|s| s == "--owner-close-curl");
    if close_curl && !close_inputs {
        return Err("--owner-close-curl needs --owner-close-inputs".into());
    }
    let args = if close_curl { &args[1..] } else { args };
    let close_tensors = args.first().is_some_and(|s| s == "--owner-close-tensors");
    if close_tensors && !close_curl {
        return Err("--owner-close-tensors needs --owner-close-curl".into());
    }
    let args = if close_tensors { &args[1..] } else { args };
    let rank_metrics = args.first().is_some_and(|s| s == "--rank-drift-metrics");
    if rank_metrics && !close_tensors {
        return Err("--rank-drift-metrics needs --owner-close-tensors".into());
    }
    let args = if rank_metrics { &args[1..] } else { args };
    let owner_incidences = args.first().is_some_and(|s| s == "--owner-incidences");
    if owner_incidences && !rank_metrics {
        return Err("--owner-incidences needs --rank-drift-metrics".into());
    }
    let args = if owner_incidences { &args[1..] } else { args };
    let owner_slopes = args.first().is_some_and(|s| s == "--owner-slopes");
    let face_view = match args.first().map(String::as_str) {
        Some("--shared-operator-faces" | "--owner-slopes") => Some(false),
        Some("--audit-operator-faces") => Some(true),
        _ => None,
    };
    let first_ring = face_view.is_some() || args.first().is_some_and(|s| s == "--first-ring-keys");
    let sparse_setup = first_ring || args.first().is_some_and(|s| s == "--sparse-setup");
    let transport_adjacency =
        sparse_setup || args.first().is_some_and(|s| s == "--transport-adjacency");
    if transport_adjacency && !owner_incidences {
        return Err("sparse operator choices need --owner-incidences".into());
    }
    let args = if transport_adjacency {
        &args[1..]
    } else {
        args
    };
    let path_halo = args.first().is_some_and(|s| s == "--path-halo");
    let tight_path = path_halo || args.first().is_some_and(|s| s == "--tight-path");
    if tight_path && !owner_proofs {
        return Err("--tight-path and --path-halo need distributed owner proofs".into());
    }
    let args = if tight_path { &args[1..] } else { args };
    let cap_clock = args.first().is_some_and(|s| s == "--cap-clock");
    if cap_clock && !stencil_open {
        return Err("--cap-clock needs --stencil-open".into());
    }
    let args = if cap_clock { &args[1..] } else { args };
    let export = args.first().is_some_and(|s| s == "--audit-surface-export");
    if export && !owner_slopes {
        return Err("--audit-surface-export requires --owner-slopes".into());
    }
    let args = if export { &args[1..] } else { args };
    let reader = args
        .first()
        .and_then(|s| s.strip_prefix("--restart-reader="))
        .map(str::parse::<usize>)
        .transpose()?;
    let time_serial = args.first().is_some_and(|s| s == "--time-serial-restart");
    let args = if reader.is_some() || time_serial {
        &args[1..]
    } else {
        args
    };
    let (parent_assembly, args) = match args.first().map(String::as_str) {
        Some("--owner-restart") => (ParentAssembly3::Distributed, &args[1..]),
        Some("--audit-restart") => (ParentAssembly3::Audit, &args[1..]),
        _ => (ParentAssembly3::Replicated, args),
    };
    if parent_assembly != ParentAssembly3::Replicated && reader.is_none() {
        return Err("parent assembly requires --restart-reader=N".into());
    }
    let reject = args.first().is_some_and(|s| s == "--reject-window");
    if reject && !local_parent {
        return Err("--reject-window needs owner rollback".into());
    }
    let args = if reject { &args[1..] } else { args };
    if clip && (layout.is_none() || args.get(5).map(String::as_str) != Some("assembly")) {
        return Err(
            "--clip, --window, --fits, --linear, --potential and --peers require the MPI assembly comparison".into(),
        );
    }
    // The original five arguments still select the two-window forced
    // migration test. A sixth selects the sustained comparison.
    // A larger irregular gas control keeps the displacement relative to
    // cell width, with a shorter interval for the fixed-incidence test.
    let (args, wide_gas) = match args {
        [leading @ .., side]
            if leading.len() == 6
                && side == "8"
                && leading[0] == "irregular"
                && leading[1] == "mixed" =>
        {
            (leading, true)
        }
        _ => (args, false),
    };
    // The optional seventh argument extends the switching wave to 16³.
    let (args, large) = match args {
        [leading @ .., side]
            if leading.len() == 6
                && side == "16"
                && leading[0] == "wave"
                && leading[1] == "switch" =>
        {
            (leading, true)
        }
        _ => (args, false),
    };
    let (args, variant) = match args {
        [leading @ .., v] if leading.len() == 5 => (leading, Some(v.as_str())),
        _ => (args, None),
    };
    let predictions = variant == Some("work");
    let assembly = predictions || matches!(variant, Some("assembly" | "assembly-force"));
    let metric = assembly || matches!(variant, Some("metric" | "metric-force"));
    let profile = metric || matches!(variant, Some("measured" | "team"));
    let projection = profile
        || matches!(
            variant,
            Some("projection" | "projection-force" | "direct" | "relay")
        );
    let stencils = projection || matches!(variant, Some("stencil" | "stencil-force"));
    let one_writer = (profile && !matches!(variant, Some("metric-force" | "assembly-force")))
        || matches!(
            variant,
            Some("writer" | "writer-base" | "stencil" | "projection" | "direct" | "relay")
        );
    let routed = stencils || matches!(variant, Some("route" | "route-force" | "writer"));
    let compare = routed || one_writer || variant == Some("baseline");
    let policy = match variant {
        None
        | Some(
            "forced" | "route-force" | "stencil-force" | "projection-force" | "metric-force"
            | "assembly-force",
        ) => None,
        Some(
            "retain" | "penalty" | "route" | "baseline" | "writer" | "writer-base" | "stencil"
            | "projection" | "direct" | "relay" | "measured" | "team" | "metric" | "assembly"
            | "work",
        ) => Some(BalancePolicy3 {
            imbalance_percent: 15,
            change_cost: if variant == Some("penalty") {
                u32::MAX
            } else {
                0
            },
        }),
        _ => {
            return Err(
                "expected forced|retain|penalty|route|route-force|baseline|writer|writer-base|stencil|stencil-force|projection|projection-force|direct|relay|measured|team|metric|metric-force|assembly|assembly-force|work"
                    .into(),
            );
        }
    };
    // The rejection probe must start unweighted. With the normal policy,
    // a forced close-weighted rebalance would just reproduce the opening cut.
    let policy = if reject { None } else { policy };
    let [problem, mode, source, stop, destination] = args else {
        return Err("expected gas|wave|irregular mixed|deep new|PATH pending|end PATH".into());
    };
    if !matches!(problem.as_str(), "gas" | "wave" | "irregular")
        || !(matches!(mode.as_str(), "mixed" | "deep") || (mode == "switch" && variant.is_some()))
        || !matches!(stop.as_str(), "pending" | "end")
        || (source != "new" && stop != "end")
    {
        return Err("invalid moving owner case".into());
    }
    if scaling {
        let expected = if layout.is_some() {
            "assembly"
        } else {
            "forced"
        };
        if problem != "wave"
            || mode != "switch"
            || source != "new"
            || stop != "end"
            || window_owners != layout.is_some()
            || variant != Some(expected)
        {
            return Err("scaling requires a fresh switching wave with serial forced or MPI --window/--fits/--linear/--potential/--peers assembly".into());
        }
        scaling::cpu(layout.map_or(0, Layout::rank))?;
    }
    let (n, end): (usize, f64) = if wide_gas {
        (8, 2_f64.powi(-23))
    } else if problem == "irregular" {
        (4, 2_f64.powi(-19))
    } else {
        (if large { 16 } else { 8 }, 1. / 512.)
    };
    let windows = if variant.is_some() { 4 } else { 2 };
    let key = format!("moving-owners-v1/{problem}/{mode}/{n}/{windows}");
    let key = key.as_bytes();
    if (reader.is_some() || time_serial) && (source == "new" || layout.is_none()) {
        return Err("restart options require an MPI run with a pending checkpoint".into());
    }
    let rank = layout.map_or(0, Layout::rank);
    let next_caps = || {
        (0..n.pow(3))
            .map(|i| {
                let cap = end / windows as f64;
                if i % n < n / 2 { cap } else { cap / 2. }
            })
            .collect::<Vec<_>>()
    };
    // Only the assembly control uses replicated drift tessellation.
    let assembly = assembly && !clip;
    let configure = |run: MovingSteps3| -> Result<Driver<'_, LOCAL>> {
        let mut driver: Driver<'_, LOCAL> = match layout {
            Some(l) if predictions => Driver::parallel(
                run.distribute_assembly_work(l, policy.ok_or("missing work policy")?)?,
            )?,
            Some(l) if assembly => Driver::parallel(run.distribute_assembly(l, policy)?)?,
            Some(l) if split_gas => Driver::parallel(run.distribute_partitioned_gas(l, policy)?)?,
            Some(l) if split_mean => Driver::parallel(run.distribute_partitioned_mean(l, policy)?)?,
            Some(l) if owner_lloyd => Driver::parallel(run.distribute_owner_lloyd(l, policy)?)?,
            Some(l) if owner_columns => Driver::parallel(run.distribute_owner_columns(l, policy)?)?,
            Some(l) if incident_supports => {
                Driver::parallel(run.distribute_incident_supports(l, policy)?)?
            }
            Some(l) if local_sweeps => Driver::parallel(run.distribute_local_sweeps(l, policy)?)?,
            Some(l) if local_lloyd => Driver::parallel(run.distribute_local_lloyd(l, policy)?)?,
            Some(l) if owner_proofs => Driver::parallel(run.distribute_owner_proofs(l, policy)?)?,
            Some(l) if compact_lloyd => Driver::parallel(run.distribute_compact_lloyd(l, policy)?)?,
            Some(l) if sync_rows => Driver::parallel(run.distribute_synchronized_rows(l, policy)?)?,
            Some(l) if potential => Driver::parallel(run.distribute_potential_halo(l, policy)?)?,
            Some(l) if local_linear => Driver::parallel(run.distribute_linear_fits(l, policy)?)?,
            Some(l) if local_fits => Driver::parallel(run.distribute_fits(l, policy)?)?,
            Some(l) if window_owners => Driver::parallel(run.distribute_window(l, policy)?)?,
            Some(l) if clip => Driver::parallel(run.distribute_clipped(l, policy)?)?,
            Some(l) if metric => Driver::parallel(run.distribute_metric(l, policy)?)?,
            Some(l) if projection => Driver::parallel(run.distribute_projection(l, policy)?)?,
            Some(l) if stencils => Driver::parallel(run.distribute_stencils(l, policy)?)?,
            Some(l) if routed => Driver::parallel(run.distribute_routed(l, policy)?)?,
            Some(l) => Driver::parallel(match policy {
                Some(p) => run.distribute_balanced(l, p)?,
                None => run.distribute(l)?,
            })?,
            None => Driver::Serial(Box::new(run)),
        };
        if tight_path {
            let Driver::Parallel(run) = &mut driver else {
                return Err("--tight-path and --path-halo need MPI".into());
            };
            if path_halo {
                run.enable_path_halo()?;
            } else {
                run.enable_tight_path()?;
            }
        }
        if lloyd_close {
            let Driver::Parallel(run) = &mut driver else {
                return Err("--lloyd-close needs MPI".into());
            };
            let enabled = if let Some(audit) = face_view {
                if problem != "irregular" {
                    return Err("shared operator faces require the irregular Lloyd problem".into());
                }
                if owner_slopes {
                    run.enable_owner_slopes()?
                } else {
                    run.enable_shared_operator_faces(audit)?
                }
            } else if first_ring && problem == "irregular" {
                run.enable_first_ring_keys()?
            } else if sparse_setup && problem == "irregular" {
                run.enable_sparse_setup()?
            } else if transport_adjacency && problem == "irregular" {
                run.enable_transport_adjacency()?
            } else if owner_incidences && problem == "irregular" {
                run.enable_owner_incidences()?
            } else if rank_metrics && problem == "irregular" {
                run.enable_rank_drift_metrics()?
            } else if close_tensors && problem == "irregular" {
                run.enable_owner_close_tensors()?
            } else if close_curl && problem == "irregular" {
                run.enable_owner_close_curl()?
            } else if close_inputs && problem == "irregular" {
                run.enable_owner_close_inputs()?
            } else if close_field && problem == "irregular" {
                run.enable_owner_close_field()?
            } else if close_matrix && problem == "irregular" {
                run.enable_owner_close_matrix()?
            } else if owner_gas && problem == "irregular" {
                run.enable_owner_gas_close()?
            } else if writer_rates && problem == "irregular" {
                run.enable_writer_rates()?
            } else if compact_columns && problem == "irregular" {
                run.enable_compact_columns()?
            } else if stencil_open && problem == "irregular" {
                run.enable_stencil_open()?
            } else if owner_parent && problem == "irregular" {
                run.enable_owner_parent()?
            } else if replay_planes {
                run.enable_plane_replay()?
            } else if incident_close {
                run.enable_incident_close()?
            } else {
                run.enable_lloyd_close()?
            };
            if enabled != (problem != "wave") {
                return Err("wrong Lloyd closure selection".into());
            }
            if cap_clock {
                run.enable_cap_clock()?;
            }
        }
        Ok(driver)
    };
    let mut driver = if let (Some(reader), Some(l)) = (reader, layout) {
        use mhd_parallel::reduction::Reductions;
        let (run, meta, profile) = DistributedMovingSteps3::from_checkpoint_with_assembly(
            l,
            reader,
            || Ok(fs::read(source)?),
            |parent| match configure(parent)? {
                Driver::Parallel(session) => Ok(*session),
                Driver::Serial(_) => Err("expected distributed restart".into()),
            },
            Some(&l.team),
            parent_assembly,
        )?;
        if let Some(w) = profile.work {
            eprintln!(
                "PARENT {rank} {} {} {} {} {} {} {} {} {} {} {} {}",
                u8::from(parent_assembly == ParentAssembly3::Audit),
                w.cells,
                w.faces,
                w.local_clips,
                w.local_solves,
                w.clips.owners,
                w.clips.candidate_planes,
                w.clips.retained_planes,
                w.clips.bytes,
                w.clipping.as_nanos(),
                w.assembly.as_nanos(),
                w.audit.as_nanos()
            );
        }
        let [pending] = l.sum_words([run.local_pending_cells() as i64]);
        if meta != key || pending <= 0 {
            return Err("wrong pending owner checkpoint".into());
        }
        eprintln!(
            "RESTART {rank} {reader} {} {} {} {} {} {} {} {}",
            profile.ticks,
            profile.parent_bytes,
            profile.clock_bytes,
            profile.read.as_nanos(),
            profile.parent.as_nanos(),
            profile.setup.as_nanos(),
            profile.replay.as_nanos(),
            profile.verify.as_nanos()
        );
        Driver::Parallel(Box::new(run))
    } else {
        let start = Instant::now();
        let run = if source == "new" {
            let initial = if mode == "switch" { "mixed" } else { mode };
            fixture::start(problem, initial, n, end, windows, [0.; 3])?
        } else {
            let (run, meta) = MovingSteps3::from_checkpoint(&fs::read(source)?)?;
            if meta != key || run.pending_cells() == 0 {
                return Err("wrong pending owner checkpoint".into());
            }
            run
        };
        let restored = start.elapsed();
        let setup = Instant::now();
        let driver = configure(run)?;
        if time_serial {
            eprintln!(
                "SERIAL_RESTART {rank} {} {}",
                restored.as_nanos(),
                setup.elapsed().as_nanos()
            );
        }
        driver
    };
    if mode == "switch" && variant == Some("retain") && source == "new" && stop == "end" {
        if let Driver::Parallel(run) = &mut driver {
            let before = run.checkpoint_bytes(key)?;
            let mut caps = next_caps();
            if rank == 0 {
                caps[0] /= 2.;
            }
            if run.set_cell_step_caps(caps).is_ok() || run.checkpoint_bytes(key)? != before {
                return Err("inconsistent caps accepted or modified the state".into());
            }
            eprintln!("REJECT {rank} caps");
        }
    }
    let received = || layout.map_or(0, |l| l.bytes_received.get());
    let mut rebalanced = false;
    if source != "new" {
        if let Driver::Parallel(run) = &mut driver {
            let snapshot =
                |run: &DistributedMovingSteps3<'_, MpiLayout<'_>,LOCAL>| -> Result<Option<Vec<u8>>> {
                    if one_writer {
                        run.checkpoint_on_rank(key, 0)
                    } else {
                        Ok(Some(run.checkpoint_bytes(key)?))
                    }
                };
            let b = snapshot(run)?;
            let m = if policy.is_some() {
                Migration3::default()
            } else {
                run.rebalance()?
            };
            if b != snapshot(run)? {
                return Err("migration changed the restarted ledger".into());
            }
            println!(
                "RESUME {rank} {} {} {} {} {}",
                run.local_cells(),
                run.local_pending_cells(),
                m.sent,
                m.received,
                m.sent_pending
            );
        }
        rebalanced = true;
    }
    // Exercise explicit rejection before measuring a fresh replay. Both
    // pending migration and a single-writer image must leave the opening
    // rollback cut unchanged.
    if reject {
        let Driver::Parallel(run) = &mut driver else {
            return Err("parallel rollback required".into());
        };
        if source != "new" || run.resident_parent().is_none() {
            return Err("rejection test requires a fresh parent".into());
        }
        let parent = run.checkpoint_bytes(key)?;
        for _ in 0..2 {
            if run.advance()?.event.synchronized {
                return Err("missing mixed trial".into());
            }
        }
        let wait = run.local_pending_cells();
        let storage = run.rollback_storage().ok_or("no local rollback records")?;
        let pre = run.checkpoint_on_rank(key, 0)?;
        let migration = run.rebalance()?;
        if run.rollback_storage() != Some(storage) || pre != run.checkpoint_on_rank(key, 0)? {
            return Err("migration changed the parent or trial".into());
        }
        run.rollback_window()?;
        if run.resident_parent().is_none()
            || run.rollback_storage().is_some()
            || run.local_pending_cells() != 0
            || run.local_cells() != 0
            || run.local_commits() != 0
            || run.checkpoint_bytes(key)? != parent
        {
            return Err("rollback did not restore the accepted clock".into());
        }
        eprintln!(
            "RESTORED {rank} {wait} {} {} {}",
            migration.sent, migration.received, migration.sent_pending
        );
    }
    let initial_bytes = received();
    let mut window = 0;
    let mut opening = true;
    let mut elapsed = Duration::ZERO;
    let mut previous = [0; 4];
    for step in 1..=windows * 16 {
        if mode == "switch" && opening && window == 2 {
            driver = match driver {
                Driver::Serial(run) => {
                    Driver::Serial(Box::new(run.with_cell_step_caps(next_caps())?))
                }
                Driver::Parallel(mut run) => {
                    run.set_cell_step_caps(next_caps())?;
                    Driver::Parallel(run)
                }
            };
        }
        let exchange = || layout.map_or(0., |l| l.exchange_seconds.get());
        let exchange_before = scaling.then(exchange);
        let before = received();
        let start = Instant::now();
        let mut phases = None;
        let report = match &mut driver {
            Driver::Serial(run) => run.advance()?,
            Driver::Parallel(run) if profile => {
                let l = layout.ok_or("no team layout")?;
                let team = (variant != Some("measured")).then_some(&l.team);
                let (event, times) = run.advance_profiled(team)?;
                phases = Some(times);
                event
            }
            Driver::Parallel(run) => run.advance()?,
        };
        let advance = start.elapsed();
        elapsed += advance;
        let advanced = received();
        if let Some(before) = exchange_before {
            let (flux, induction) =
                phases.map_or((0, 0), |p| (p.flux.as_nanos(), p.induction.as_nanos()));
            let comm = exchange() - before;
            eprintln!(
                "SCALE {rank} {step} {} {flux} {induction} {comm:.9}",
                advance.as_nanos()
            );
        }
        if let Some(p) = phases {
            eprintln!(
                "WINDOW {rank} {step} {} {} {} {} {} {} {:.9} {:.9} {:.9}",
                p.local_predictions,
                p.local_proofs,
                p.prediction_clips,
                p.prediction_bytes,
                p.path_checks,
                p.path_bytes,
                p.motion.as_secs_f64(),
                p.restaging.as_secs_f64(),
                p.path_proof.as_secs_f64()
            );
            if owner_lloyd {
                if let Some([n, own, gas, a, bytes]) = p.opening_rows {
                    if !stencil_open || own > gas || gas > a || a > n {
                        return Err("invalid opening stencil sizes".into());
                    }
                    if p.clock_caps_certified.is_some() != cap_clock {
                        return Err("missing or unexpected opening clock vote".into());
                    }
                    if let Some(certified) = p.clock_caps_certified {
                        if certified && bytes != 0 {
                            return Err("certified clock received limit blocks".into());
                        }
                        eprintln!(
                            "CAPCLOCK {rank} {step} {} {n} {own} {bytes}",
                            u8::from(certified)
                        );
                    }
                    eprintln!("OPENROWS {rank} {step} {n} {own} {gas} {a} {bytes}");
                }
                if let Some([saved, rows, cols, remote, sources, sent, received, bytes]) =
                    p.opening_matrix
                {
                    if saved != usize::from(compact_columns)
                        || (saved == 1 && [sent, received, bytes] != [0; 3])
                        || (saved == 0
                            && (remote != received || bytes != 136 * sources + 40 * remote))
                    {
                        return Err("unmatched opening projection columns".into());
                    }
                    eprintln!(
                        "OPENMATRIX {rank} {step} {saved} {rows} {cols} {remote} {sources} {sent} {received} {bytes}"
                    );
                }
                if let Some([global, local, bytes]) = p.parent_exchange {
                    if !owner_parent || problem != "irregular" {
                        return Err("unexpected accepted-state exchange".into());
                    }
                    eprintln!("RESUPPLY {rank} {step} {global} {local} {bytes}");
                }
                if let Some([old, new, moved, total]) = p.reopened_faces {
                    if !incident_close
                        || report.event.synchronized
                        || p.sweep_faces != new
                        || total != p.sweep_global
                        || old > total
                        || new > total
                        || moved > p.cells
                    {
                        return Err("invalid Lloyd opening incidence".into());
                    }
                    eprintln!("REOPEN {rank} {step} {old} {new} {moved} {total}");
                }
                if p.close_curl.is_some() != (close_curl && p.close_field.is_some()) {
                    return Err("unmatched closing curl census".into());
                }
                if let Some([samples, held, sent, received]) = p.close_curl {
                    let [n, own, _, _, _, slopes, _] =
                        p.magnetic_inputs.ok_or("missing closing stencils")?;
                    let peers = layout.ok_or("missing curl layout")?.ranks().get() - 1;
                    if !p.synchronized_rows
                        || !p.local_fits
                        || !p.local_matrix
                        || !p.incident_supports
                        || p.motion_rows.is_none()
                        || own != p.derivative_rows
                        || p.field_rows != own
                        || !(slopes..=n).contains(&p.quadratic_fits)
                        || !(p.quadratic_fits..=samples).contains(&held)
                        || sent > peers
                        || received > peers
                    {
                        return Err("invalid closing curl inventory".into());
                    }
                    eprintln!(
                        "CLOSECURL {rank} {step} {n} {own} {samples} {held} {sent} {received}"
                    );
                }
                if p.close_matrix_key.is_some() != p.close_gas.is_some() {
                    return Err("unmatched closing projection and gas inventories".into());
                }
                if let Some(key) = p.close_matrix_key {
                    let own = p.close_gas.ok_or("missing closing gas")?[1];
                    if p.local_matrix != close_matrix
                        || p.local_linear != close_matrix
                        || !(own..=p.cells).contains(&p.linear_fits)
                        || p.gas_fits > p.cells
                        || (!close_matrix
                            && (p.linear_fits != p.cells || p.matrix_rows != p.matrix_columns))
                    {
                        return Err("wrong closing fit or projection inventory".into());
                    }
                    let mut hash = String::with_capacity(64);
                    for byte in key {
                        write!(&mut hash, "{byte:02x}")?;
                    }
                    eprintln!(
                        "CLOSEMATRIX {rank} {step} {} {} {} {} {} {} {} {hash}",
                        u8::from(close_matrix),
                        p.cells,
                        own,
                        p.linear_fits,
                        p.gas_fits,
                        p.matrix_rows,
                        p.matrix_columns
                    );
                }
                if p.close_field.is_some() != (close_field && p.close_gas.is_some()) {
                    return Err("unmatched closing field and gas".into());
                }
                if p.close_cell_blocks.is_some() != (owner_slopes && p.close_field.is_some()) {
                    return Err("missing or unexpected owner cell intervals".into());
                }
                if p.close_cell_blocks.is_some() {
                    let [
                        n,
                        cap,
                        slot,
                        tensors,
                        fans,
                        detail,
                        header,
                        polygons,
                        arrays,
                    ] = p.accepted_surfaces.ok_or("missing accepted surfaces")?;
                    let [directory, _, full, transport, _, remote, _, _, _] =
                        p.accepted_routing.ok_or("missing surface routing")?;
                    if n != p.sweep_global
                        || cap < full
                        || full + transport + remote != n
                        || if directory == 0 {
                            full != n
                        } else {
                            directory != n || full != tensors
                        }
                        || slot == 0
                        || detail == 0
                        || fans > p.support_faces
                        || tensors > n
                        || tensors < p.support_faces
                        || polygons < 72 * p.support_faces
                        || arrays < 80 * fans
                    {
                        return Err("inconsistent accepted surfaces".into());
                    }
                    eprintln!(
                        "SURFACES {rank} {step} {n} {cap} {slot} {tensors} {fans} {detail} {header} {polygons} {arrays}"
                    );
                }
                if owner_slopes {
                    for (label, routing) in [
                        ("FACECUT", p.accepted_routing),
                        ("OPENFACECUT", p.reopened_routing),
                    ] {
                        if let Some(
                            [
                                n,
                                width,
                                full,
                                traces,
                                trace_width,
                                remote,
                                remote_width,
                                headers,
                                export,
                            ],
                        ) = routing
                        {
                            if export != 0 {
                                return Err("unexpected dense surface export".into());
                            }
                            eprintln!(
                                "{label} {rank} {step} {n} {width} {full} {traces} {trace_width} {remote} {remote_width} {headers} {export}"
                            );
                        }
                    }
                }
                if let Some([n, own, temporary, witness, kept]) = p.close_field {
                    let [total, cells, _, _, union, _] = p.close_gas.ok_or("missing field cut")?;
                    let dense = rank == 0 && !owner_slopes;
                    if n != total
                        || own != cells
                        || kept != own
                        || temporary != if dense { n } else { union }
                        || witness != if dense { n } else { own }
                    {
                        return Err("wrong synchronized magnetic storage".into());
                    }
                    eprintln!("CLOSEFIELD {rank} {step} {n} {own} {temporary} {witness} {kept}");
                }
                if p.magnetic_inputs.is_some()
                    != (close_inputs && (p.close_field.is_some() || p.opening_rows.is_some()))
                {
                    return Err("unmatched synchronized input profile".into());
                }
                if let Some([n, own, gas, a, phi, slopes, donors]) = p.magnetic_inputs {
                    if own > gas
                        || gas > phi
                        || phi > a
                        || a > n
                        || own > donors
                        || donors > slopes
                        || slopes > a
                    {
                        return Err("invalid synchronized input stencils".into());
                    }
                    eprintln!("INPUTS {rank} {step} {n} {own} {gas} {a} {phi} {slopes} {donors}");
                    for (stage, count, label) in [
                        ("moving-closed-a", a, "AVECTOR"),
                        ("moving-closed-phi", phi, "CLEANING"),
                    ] {
                        let [total, here, kept, remote, sent] = layout
                            .and_then(|l| l.last_sparse_rows(stage))
                            .ok_or("missing magnetic input traffic")?;
                        if total != n || here != own || kept != own || kept + remote != count {
                            return Err("unmatched synchronized input delivery".into());
                        }
                        eprintln!("{label} {rank} {step} {total} {here} {kept} {remote} {sent}");
                    }
                }
                if close_field && (p.close_field.is_some() || p.opening_rows.is_some()) {
                    let [n, here, kept, remote, sent] = layout
                        .and_then(|l| l.last_sparse_rows("moving-closed-field"))
                        .ok_or("missing closed magnetic traffic")?;
                    eprintln!("FIELDCUT {rank} {step} {n} {here} {kept} {remote} {sent}");
                }
                if let Some(l) =
                    layout.filter(|_| p.close_gas.is_some() || p.opening_rows.is_some())
                {
                    // After reopening, the first mixed tick can already
                    // have overwritten moving-gas. Only sample it at close.
                    let closing = p.close_gas.is_some();
                    let phase = if closing { "close" } else { "open" };
                    for (name, kind, expected) in [
                        ("moving-gas", "gas", p.close_gas.map(|v| v[4])),
                        (
                            "moving-closed-field",
                            "field",
                            p.close_field
                                .map(|v| v[2])
                                .or(p.magnetic_inputs.map(|v| v[2])),
                        ),
                        ("moving-closed-a", "a", p.magnetic_inputs.map(|v| v[3])),
                        ("moving-closed-phi", "phi", p.magnetic_inputs.map(|v| v[4])),
                    ] {
                        if let (Some(count), Some([bytes, dense])) =
                            (expected, l.last_cell_storage(name))
                        {
                            let [n, here, kept, remote, sent] = l
                                .last_sparse_rows(name)
                                .ok_or("missing synchronized cell census")?;
                            if n != p.cells || here != kept || kept + remote != count {
                                return Err("unmatched synchronized peer list".into());
                            }
                            eprintln!(
                                "SYNCROUTE {rank} {step} {phase} {kind} {n} {here} {kept} {remote} {sent} {bytes} {dense}"
                            );
                        }
                    }
                }
                if p.close_gas.is_some() != (owner_gas && p.close_rates.is_some()) {
                    return Err("unmatched closing gas and rate paths".into());
                }
                if let Some([total, own, gas, review, union, records]) = p.close_gas {
                    if !report.event.synchronized
                        || total != p.cells
                        || records != own
                        || own > gas
                        || gas.max(review) > union
                        || union > total
                        || union > gas + review
                        || p.close_rates.is_none_or(|v| v[0] != own)
                    {
                        return Err("invalid owner gas inventory".into());
                    }
                    eprintln!(
                        "CLOSEGAS {rank} {step} {total} {own} {gas} {review} {union} {records}"
                    );
                }
                if let Some([own, assembled, total, bytes, meta]) = p.close_rates {
                    let peers = layout.map_or(0, |l| l.ranks().get() - 1);
                    let intervals = p.close_cell_blocks;
                    if !writer_rates
                        || !report.event.synchronized
                        || problem != "irregular"
                        || own > total
                        || total != p.cells
                        || meta != 200 * peers
                        || if intervals.is_some() {
                            assembled != own || bytes != 0
                        } else if rank == 0 {
                            assembled != total || bytes != 128 * peers + 64 * (total - own)
                        } else {
                            assembled != 0 || bytes != 0
                        }
                    {
                        return Err("invalid Lloyd rate census".into());
                    }
                    eprintln!("WRITERRATES {rank} {step} {own} {assembled} {total} {bytes} {meta}");
                    if let Some([rounds, rows, peak, remote]) = intervals {
                        let writer = rank == 0;
                        if rounds != total.div_ceil(32)
                            || rows > 32
                            || (writer && rows != total.min(32))
                            || (!writer && rows > own)
                            || peak != 88 * rows + 128 * if writer { peers + 1 } else { 1 }
                            || remote
                                != if writer {
                                    128 * peers * rounds + 88 * (total - own)
                                } else {
                                    0
                                }
                        {
                            return Err("wrong synchronized cell intervals".into());
                        }
                        eprintln!("CELLBLOCKS {rank} {step} {rounds} {rows} {peak} {remote}");
                    }
                }
                if let Some([own, imported, total, bytes]) = p.close_fluxes {
                    let [rounds, rows, peak] = p
                        .close_flux_blocks
                        .ok_or("missing Lloyd flux block census")?;
                    let ranks = layout.ok_or("missing Lloyd layout")?.ranks().get();
                    let packets = if rank == 0 { ranks } else { 1 };
                    if !lloyd_close
                        || !report.event.synchronized
                        || problem == "wave"
                        || own > total
                        || total != report.event.committed_faces
                        || (rank == 0 && own + imported != total)
                        || (rank != 0 && (imported != 0 || bytes != 0))
                        || rounds != total.div_ceil(512)
                        || rows > 512
                        || peak != 120 * packets + 72 * rows
                        || (rank == 0
                            && (rows != total.min(512)
                                || bytes != 120 * (ranks - 1) * rounds + 72 * imported))
                    {
                        return Err("invalid Lloyd close flux census".into());
                    }
                    eprintln!("LLOYDFLUX {rank} {step} {own} {imported} {total} {bytes}");
                    eprintln!("FLUXBLOCKS {rank} {step} {rounds} {rows} {peak}");
                }
                if let Some([owned, sent, received, faces]) = p.motion_rows {
                    // A Cartesian product has local derivative rows but
                    // bypasses the general clipping kernel altogether.
                    let clips = if p.clipping.owners == 0 { 0 } else { owned };
                    if owned != p.field_rows
                        || owned != p.derivative_rows
                        || clips != p.local_clips
                        || owned + received > p.cells
                        || !(p.sweep_faces..=p.sweep_global).contains(&faces)
                    {
                        return Err("invalid owner motion census".into());
                    }
                    let [cell_bytes, face_bytes] =
                        p.motion_index_bytes.ok_or("missing motion index sizes")?;
                    if cell_bytes > 4 * (owned + received) || face_bytes > 4 * faces {
                        return Err("oversized motion index".into());
                    }
                    eprintln!(
                        "ORDINALS {rank} {step} {} {} {cell_bytes} {face_bytes}",
                        p.cells, p.sweep_global
                    );
                    eprintln!("SCALAR {rank} {step} {owned} {sent} {received} {faces}");
                }
                if let Some(resident) = p.drift_sites {
                    if !(p.local_clips..=p.clipping.owners).contains(&resident) {
                        return Err("invalid periodic drift index size".into());
                    }
                    eprintln!(
                        "DRIFT {rank} {step} {} {resident} {}",
                        p.local_clips, p.clipping.owners
                    );
                }
                if let Some(a) = p.drift_assembly {
                    if !p.incident_supports
                        || a.owned_cells != p.local_clips
                        || a.incident_faces != p.sweep_faces
                        || a.published_faces > a.incident_faces
                        || Some(a.indexed_sites) != p.drift_sites
                    {
                        return Err("invalid paired endpoint counts".into());
                    }
                    eprintln!(
                        "PAIRING {rank} {step} {} {} {} {} {} {} {} {} {} {} {}",
                        a.owned_cells,
                        a.incident_faces,
                        a.imported_clips,
                        a.certificate_bytes,
                        a.moment_bytes,
                        a.published_faces,
                        a.published_bytes,
                        a.imported_bytes,
                        u8::from(a.wide_retry),
                        p.clipping.bytes,
                        a.local_clip_bytes
                    );
                    if a.resident_polygons != p.support_faces
                        || a.resident_polygons != a.incident_faces
                    {
                        return Err("unrelated resident drift polygon".into());
                    }
                    eprintln!(
                        "POLYGONS {rank} {step} {} {} {}",
                        a.resident_polygons, p.sweep_global, a.polygon_check_bytes
                    );
                    if replay_planes {
                        if a.replayed_planes != p.sweep_global || a.clip_review.is_none() {
                            return Err("incomplete periodic plane replay".into());
                        }
                        eprintln!(
                            "PLANES {rank} {step} {} {} {}",
                            a.replayed_planes,
                            a.published_faces,
                            a.replayed_planes - a.published_faces
                        );
                    } else if a.replayed_planes != 0 {
                        return Err("unexpected periodic plane replay".into());
                    }
                    if let Some([tiles, checked, reviews, proofs, acks, traffic]) = a.clip_review {
                        eprintln!(
                            "REVIEWS {rank} {step} {tiles} {checked} {reviews} {proofs} {acks} {traffic}"
                        );
                    }
                    if report.event.synchronized
                        && p.close_curl.is_some()
                        && a.flux_moments.is_some() != close_tensors
                    {
                        return Err("wrong synchronized tensor route".into());
                    }
                    if a.metric_blocks.is_some() != (rank_metrics && a.flux_moments.is_some()) {
                        return Err("wrong drift metric route".into());
                    }
                    if let Some([made, got, local, remote]) = a.metric_blocks {
                        eprintln!("BLOCKS {rank} {step} {made} {got} {local} {remote}");
                        if let Some([resident, omitted]) = a.owner_cell_moments {
                            if !owner_slopes
                                || resident != a.owned_cells
                                || !(49 * resident..=73 * resident).contains(&omitted)
                            {
                                return Err("invalid owner second moment inventory".into());
                            }
                            eprintln!("CELLMOMENT {rank} {step} {} {resident} {omitted}", p.cells);
                        }
                        let [count, sides, slots, width] = a.incidence_storage;
                        let cells = if owner_incidences {
                            a.owned_cells
                        } else {
                            p.cells
                        };
                        if count != cells
                            || sides < 4 * count
                            || sides > slots
                            || (owner_incidences
                                && !(a.incident_faces..=2 * a.incident_faces).contains(&sides))
                            || (!owner_incidences && sides != 2 * p.sweep_global)
                        {
                            return Err("invalid cell incidence coverage".into());
                        }
                        eprintln!("INCIDENCES {rank} {step} {count} {sides} {slots} {width}");
                        if owner_incidences {
                            let [rows, edges, cap, bytes, restored] =
                                p.operator_incidences.ok_or("missing operator adjacency")?;
                            if restored != 0
                                || !(p.linear_fits..=p.cells).contains(&rows)
                                || edges < 4 * rows
                                || edges > cap
                                || edges > 2 * p.sweep_global
                                || (transport_adjacency
                                    && (cap != edges || rows > p.quadratic_fits))
                                || (!transport_adjacency
                                    && (rows != p.cells || edges != 2 * p.sweep_global))
                            {
                                return Err("invalid transport adjacency".into());
                            }
                            eprintln!(
                                "ADJACENCY {rank} {step} {rows} {edges} {cap} {bytes} {restored}"
                            );
                            if first_ring {
                                if p.reopened_operator_faces.is_some()
                                    != p.reopened_incidences.is_some()
                                {
                                    return Err("missing reopening operator face count".into());
                                }
                                let check_faces = |tag: &str,
                                                   [total, slots, width, shared, used]: [usize;
                                                       5]|
                                 -> Result<()> {
                                    if total != p.sweep_global
                                        || width == 0
                                        || used > total
                                        || shared != usize::from(face_view.is_some())
                                        || (shared == 1 && slots != 0)
                                        || (shared == 0 && slots < total)
                                        || (face_view != Some(true) && used != 0)
                                        || (face_view == Some(true)
                                            && used < p.sweep_faces
                                            && tag == "OPFACES")
                                    {
                                        return Err(
                                            "unexpected operator face storage or dense recovery"
                                                .into(),
                                        );
                                    }
                                    eprintln!(
                                        "{tag} {rank} {step} {total} {slots} {width} {shared} {used}"
                                    );
                                    Ok(())
                                };
                                check_faces(
                                    "OPFACES",
                                    p.operator_faces.ok_or("missing operator face count")?,
                                )?;
                                if let Some(inventory) = p.reopened_operator_faces {
                                    check_faces("OPENFACES", inventory)?;
                                }
                                if p.reopened_operator_cells.is_some()
                                    != p.reopened_incidences.is_some()
                                {
                                    return Err("missing reopening operator cell count".into());
                                }
                                let check_cells = |tag: &str,
                                                   [total, slots, width, shared]: [usize; 4]|
                                 -> Result<()> {
                                    if total != p.cells
                                        || width == 0
                                        || shared != usize::from(face_view.is_some())
                                        || (shared == 1 && slots != 0)
                                        || (shared == 0 && slots < total)
                                    {
                                        return Err(
                                            "unexpected operator cell storage or dense recovery"
                                                .into(),
                                        );
                                    }
                                    eprintln!(
                                        "{tag} {rank} {step} {total} {slots} {width} {shared}"
                                    );
                                    Ok(())
                                };
                                check_cells(
                                    "OPCELLS",
                                    p.operator_cells.ok_or("missing operator cell count")?,
                                )?;
                                if let Some(inventory) = p.reopened_operator_cells {
                                    check_cells("OPENCELLS", inventory)?;
                                }
                            }
                            if transport_adjacency {
                                let check = |tag: &str,
                                             record: Option<[usize; 9]>,
                                             retained: [usize; 5]|
                                 -> Result<()> {
                                    let v = record.ok_or("missing operator setup")?;
                                    let [
                                        n,
                                        live,
                                        slots,
                                        width,
                                        rebuilt,
                                        degree,
                                        samples,
                                        images,
                                        direct,
                                    ] = v;
                                    if width != bytes
                                        || rebuilt != 0
                                        || live > slots
                                        || live < 4 * n
                                        || (first_ring
                                            && (samples != 2 * p.sweep_global || direct != 0))
                                        || (!first_ring && direct != 2 * p.sweep_global)
                                        || direct > samples
                                        || !(3 * samples..=24 * samples).contains(&images)
                                        || (sparse_setup
                                            && (v[..5] != retained || degree != 4 * p.cells))
                                        || (!sparse_setup
                                            && (degree != 0 || n != p.cells || live != direct))
                                    {
                                        return Err("wrong operator setup coverage".into());
                                    }
                                    eprintln!(
                                        "{tag} {rank} {step} {n} {live} {slots} {width} {rebuilt} {degree} {samples} {images} {direct}"
                                    );
                                    Ok(())
                                };
                                check(
                                    "FITSETUP",
                                    p.fit_setup,
                                    [rows, edges, cap, bytes, restored],
                                )?;
                                if p.reopen_setup.is_some() != p.reopened_incidences.is_some() {
                                    return Err("unmatched reopened setup".into());
                                }
                                if let Some(reopened) = p.reopened_incidences {
                                    check("OPENSETUP", p.reopen_setup, reopened)?;
                                }
                            }
                            if let Some([n, links, slots, width, rebuilt]) = p.reopened_incidences {
                                if rebuilt != 0
                                    || n > p.cells
                                    || links < 4 * n
                                    || links > slots
                                    || width != bytes
                                    || (transport_adjacency && links != slots)
                                    || (!transport_adjacency && n != p.cells)
                                {
                                    return Err("invalid reopened adjacency".into());
                                }
                                eprintln!(
                                    "OPENADJ {rank} {step} {n} {links} {slots} {width} {rebuilt}"
                                );
                            }
                        }
                    }
                    if let Some([patch, dense, entries, staged, builder, assigned]) =
                        a.publication_storage
                    {
                        eprintln!(
                            "PUBLICATION {rank} {step} {patch} {dense} {entries} {staged} {builder} {assigned}"
                        );
                        if let Some([all, kept, packet_slots, cells, tile, hash, field]) =
                            a.deferred_publication
                        {
                            if dense != 0
                                || staged != 0
                                || kept > all
                                || all < a.imported_bytes + a.published_bytes
                            {
                                return Err("invalid deferred owner publication".into());
                            }
                            eprintln!(
                                "DEFERRED {rank} {step} {all} {kept} {packet_slots} {cells} {tile} {hash} {field}"
                            );
                        }
                    }
                    if let Some([kept, sent, received, bytes]) = a.flux_moments {
                        if kept != a.incident_faces + received || kept > p.sweep_global {
                            return Err("invalid face tensor coverage".into());
                        }
                        eprintln!("TENSORS {rank} {step} {kept} {sent} {received} {bytes}");
                    }
                }
                let [checked, extra] = p.mean_rows;
                eprintln!("MEAN {rank} {step} {checked} {extra}");
                eprintln!(
                    "PREDICTED {rank} {step} {} {} {}",
                    p.owner_rebuilds, p.peak_prediction_sites, p.prediction_retries
                );
            }
            if local_sweeps && p.cells > 0 {
                if incident_supports {
                    let expected = if p.incident_supports {
                        p.sweep_faces
                    } else {
                        p.sweep_global
                    };
                    // Synchronized magnetic rows use local polygons
                    // even while the parent retains all vertex supports.
                    let polygons = if p.synchronized_rows {
                        p.sweep_faces
                    } else {
                        expected
                    };
                    if (p.incident_supports
                        && report.event.synchronized
                        && (!incident_close || p.close_fluxes.is_none()))
                        || (p.synchronized_rows && !report.event.synchronized)
                        || p.support_faces != expected
                        || p.polygon_rates != polygons
                        || !(expected..=p.sweep_global).contains(&p.moment_faces)
                        || p.support_vertices < 3 * expected
                        || p.support_planes < 3 * p.support_vertices
                    {
                        return Err("invalid support census".into());
                    }
                    if owner_columns {
                        let [sent, received, bytes] = p.column_exchange;
                        if p.moment_faces
                            != (if p.synchronized_rows && p.close_curl.is_none() {
                                p.sweep_global
                            } else {
                                p.support_faces
                            })
                            || (!p.incident_supports && p.column_exchange != [0; 3])
                        {
                            return Err("invalid owner-column census".into());
                        }
                        eprintln!("COLUMNS {rank} {step} {sent} {received} {bytes}");
                    }
                    let [total, stored] = p.face_clocks.ok_or("missing face clock census")?;
                    if total != p.sweep_global || stored != p.sweep_faces {
                        return Err("unmatched swept faces and timing records".into());
                    }
                    eprintln!("FACECLOCK {rank} {step} {total} {stored}");
                    let [count, pairs, bytes] = p.clock_pairs.ok_or("missing clock pair census")?;
                    let share = first_ring && problem == "irregular";
                    if count != total
                        || pairs != if share { 0 } else { count }
                        || bytes < pairs * size_of::<[usize; 2]>()
                        || (share && bytes != 0)
                    {
                        return Err("unmatched clock pair storage".into());
                    }
                    eprintln!("TIMEPAIRS {rank} {step} {count} {pairs} {bytes}");
                    if let Some(
                        [
                            owned,
                            gas,
                            traces,
                            ledger_bytes,
                            face_bytes,
                            gas_bytes,
                            trace_bytes,
                        ],
                    ) = p.inverse_indices
                    {
                        let cells = p.cells;
                        let payload = |n: usize, local: usize| {
                            if local == n {
                                0
                            } else if n > u32::MAX as usize {
                                local * size_of::<usize>()
                            } else {
                                (4 * local).min(8 * n.div_ceil(32))
                            }
                        };
                        if owned > gas
                            || gas > cells
                            || traces > gas
                            || stored > total
                            || ledger_bytes != payload(cells, owned)
                            || face_bytes != payload(total, stored)
                            || gas_bytes != payload(cells, gas)
                            || trace_bytes != payload(cells, traces)
                        {
                            return Err("unmatched inverse index inventory".into());
                        }
                        let previous = cells
                            * (size_of::<Option<usize>>() + 2 * size_of::<usize>())
                            + total * size_of::<usize>();
                        eprintln!(
                            "INVERSE {rank} {step} {cells} {total} {owned} {stored} {gas} {traces} {ledger_bytes} {face_bytes} {gas_bytes} {trace_bytes} {previous}"
                        );
                    }
                    if let Some([total, local, bytes]) = p.reopened_routes {
                        eprintln!("OPENROUTE {rank} {step} {total} {local} {bytes}");
                    }
                    if let Some(count) = p.reused_flux_jobs {
                        if !owner_slopes || count > p.sweep_global {
                            return Err("invalid reused producer count".into());
                        }
                        eprintln!("FLUXJOBS {rank} {step} {count} {}", p.sweep_global);
                    }
                    eprintln!(
                        "MOMENTS {rank} {step} {} {} {} {}",
                        p.support_faces,
                        p.moment_faces - p.support_faces,
                        p.moment_faces,
                        p.sweep_global
                    );
                    eprintln!(
                        "SUPPORTS {rank} {step} {} {} {} {} {} {} {}",
                        u8::from(p.incident_supports),
                        p.support_faces,
                        p.support_vertices,
                        p.support_planes,
                        p.polygon_rates,
                        p.sweep_faces,
                        p.sweep_global
                    );
                }
                if p.sweep_producers > p.sweep_faces
                    || p.sweep_faces > p.sweep_global
                    || p.sweep_global == 0
                {
                    return Err("invalid sweep census".into());
                }
                eprintln!(
                    "SWEEPS {rank} {step} {} {} {} {}",
                    p.sweep_faces,
                    p.sweep_producers,
                    p.sweep_global,
                    p.sweep_time.as_nanos()
                );
            }
            if tight_path {
                let [broad, kept] = p.path_sites;
                if kept > broad || kept < p.local_proofs || (p.local_proofs == 0 && broad != 0) {
                    return Err("invalid swept site counts".into());
                }
                eprintln!("PATHSITES {rank} {step} {} {broad} {kept}", p.local_proofs);
                if path_halo {
                    let [total, local] = p.path_index;
                    if local > total
                        || local < p.local_proofs
                        || (p.local_proofs == 0 && local != 0)
                    {
                        return Err("invalid trajectory patch counts".into());
                    }
                    eprintln!("PATHHALO {rank} {step} {total} {local}");
                }
            }
            if owner_proofs && p.prediction_clips > 0 {
                eprintln!(
                    "LLOYD {rank} {step} {} {} {} {} {}",
                    p.lloyd_cells,
                    p.lloyd_faces,
                    p.lloyd_global_faces,
                    p.lloyd_imports,
                    p.lloyd_received
                );
            }
            if sync_rows && report.event.synchronized {
                eprintln!(
                    "SYNCROWS {rank} {step} {} {} {}",
                    u8::from(p.synchronized_rows),
                    p.derivative_rows,
                    p.cells
                );
            }
            let c = p.clipping;
            eprintln!(
                "CLIP {rank} {step} {} {} {} {} {} {:.9}",
                p.local_clips,
                c.owners,
                c.candidate_planes,
                c.retained_planes,
                c.bytes,
                p.tessellation.as_secs_f64()
            );
            eprintln!(
                "PHASE {rank} {step} {} {} {} {} {:.9} {:.9} {:.9} {:.9} {:.9}",
                p.workers,
                p.cells,
                p.derivative_rows,
                p.field_rows,
                p.opening.as_secs_f64(),
                p.geometry.as_secs_f64(),
                p.prediction.as_secs_f64(),
                p.rates.as_secs_f64(),
                p.correction.as_secs_f64()
            );
            if potential && scaling {
                eprintln!(
                    "SUBSCRIBE {rank} {step} {} {} {}",
                    u8::from(peers),
                    p.potential_plan.as_nanos(),
                    p.projection_setup.as_nanos()
                );
            }
            eprintln!(
                "FITS {rank} {step} {} {}",
                u8::from(p.local_fits),
                p.quadratic_fits
            );
            if owner_slopes {
                if p.sample_work.map(|w| w[0]) != Some(p.moment_faces)
                    || p.reopening_sample_work.is_some() != p.reused_fits.is_some()
                {
                    return Err("unmatched magnetic sample counts".into());
                }
                for (tag, work) in [
                    ("SAMPLES", p.sample_work),
                    ("OPENSAMPLES", p.reopening_sample_work),
                ] {
                    if let Some([faces, sides, prepared, uses, built, peak]) = work {
                        if sides > 2 * faces || prepared > sides || peak > built || built > uses {
                            return Err("invalid moving magnetic sample inventory".into());
                        }
                        eprintln!(
                            "{tag} {rank} {step} {faces} {sides} {prepared} {uses} {built} {peak}"
                        );
                    }
                }
                if p.reused_fits != p.reopened_incidences.map(|values| values[0]) {
                    return Err("incomplete static magnetic reuse".into());
                }
                if let Some(rows) = p.reused_fits {
                    eprintln!("REUSEFITS {rank} {step} {rows}");
                }
                for (tag, counts, expected) in [
                    ("LIMITED", p.limited_slopes, true),
                    (
                        "OPENLIMITED",
                        p.reopening_slopes,
                        p.reopened_operator_faces.is_some(),
                    ),
                ] {
                    if counts.is_some() != expected {
                        return Err("unmatched owner limiter inventory".into());
                    }
                    if let Some([owned, donors, sent, received]) = counts {
                        if owned + received != donors
                            || donors > p.cells
                            || (tag == "LIMITED" && donors > p.quadratic_fits)
                        {
                            return Err("invalid owner limiter delivery".into());
                        }
                        eprintln!("{tag} {rank} {step} {owned} {donors} {sent} {received}");
                    }
                }
            }
            if local_linear {
                eprintln!(
                    "LINEAR {rank} {step} {} {}",
                    u8::from(p.local_linear),
                    p.linear_fits
                );
            }
            eprintln!(
                "MATRIX {rank} {step} {} {} {} {}",
                u8::from(p.local_matrix),
                p.matrix_rows,
                p.matrix_columns,
                p.gas_fits
            );
            if metric && !report.event.synchronized {
                let [n, here, kept, remote, sent] = layout
                    .and_then(|l| l.last_sparse_rows("moving-field"))
                    .ok_or("missing field delivery")?;
                eprintln!("FIELD {rank} {step} {n} {here} {kept} {remote} {sent}");
                if let Some(l) = layout {
                    for (name, tag) in [
                        ("moving-gas", "GASROUTE"),
                        ("moving-field", "FIELDROUTE"),
                        ("moving-fold", "FOLDROUTE"),
                    ] {
                        if let Some([bytes, dense]) = l.last_cell_storage(name) {
                            let [n, here, kept, remote, sent] =
                                l.last_sparse_rows(name).ok_or("missing cell row census")?;
                            eprintln!(
                                "{tag} {rank} {step} {n} {here} {kept} {remote} {sent} {bytes} {dense}"
                            );
                        }
                    }
                }
                if potential && p.local_fits {
                    let [n, here, kept, remote, sent] = layout
                        .and_then(|l| l.last_sparse_rows("moving-potential"))
                        .ok_or("missing potential delivery")?;
                    if let Some([bytes, dense]) = layout.and_then(|l| l.last_potential_storage()) {
                        eprintln!(
                            "POTROUTE {rank} {step} {n} {here} {kept} {remote} {sent} {bytes} {dense}"
                        );
                    }
                    eprintln!("POTENTIAL {rank} {step} {n} {here} {kept} {remote} {sent}");
                }
            }
        }
        if incident_supports {
            let Driver::Parallel(run) = &driver else {
                return Err("no retained sweep session".into());
            };
            let expected = (!report.event.synchronized)
                .then_some([run.local_cells(), run.local_face_samples()]);
            if run.retained_sweep_storage() != expected {
                return Err("retained sweep does not match local cell and face counts".into());
            }
        }
        if LOCAL {
            let Driver::Parallel(run) = &driver else {
                return Err("no parallel session".into());
            };
            let census = run.rollback_storage();
            if let Some([global, local, bytes]) = run.accepted_storage() {
                if !owner_parent
                    || !report.event.synchronized
                    || census.is_some()
                    || run.resident_parent().is_some()
                {
                    return Err("wrong accepted storage clock".into());
                }
                eprintln!("ACCEPTED {rank} {step} {global} {local} {bytes}");
            }
            if census.is_none() != report.event.synchronized
                || (run.closed_field().is_some() || run.closed_field_storage().is_some())
                    != report.event.synchronized
                || (run.closed_field_storage().is_some()
                    != (close_field && run.accepted_storage().is_some()))
                || ((!lloyd_close || problem == "wave")
                    && run.resident_parent().is_some() != report.event.synchronized)
            {
                return Err("rollback storage clock mismatch".into());
            }
            if let Some([global, local, bytes]) = census {
                eprintln!("BACKUP {rank} {step} {global} {local} {bytes}");
            }
        }
        let writer = if one_writer && step % 2 == 1 {
            layout.map_or(0, |l| l.ranks().get() - 1)
        } else {
            0
        };
        let output_start = scaling.then(Instant::now);
        let (finished, bytes) = match &driver {
            Driver::Serial(run) => (run.is_finished(), Some(run.checkpoint_bytes(key)?)),
            Driver::Parallel(run) if one_writer => {
                (run.is_finished(), run.checkpoint_on_rank(key, writer)?)
            }
            Driver::Parallel(run) => (run.is_finished(), Some(run.checkpoint_bytes(key)?)),
        };
        if let Some(stamp) = output_start {
            let prep = stamp.elapsed();
            let diagnostic = if report.event.synchronized {
                let stamp = Instant::now();
                let state = match &driver {
                    Driver::Serial(run) => {
                        let s = run.synchronized();
                        (s.time(), s.geometry(), s.field())
                    }
                    Driver::Parallel(run) => run.closed_field().ok_or("missing closed state")?,
                };
                scaling::divergence(state, rank, step, report.event.time)?;
                stamp.elapsed()
            } else {
                Duration::ZERO
            };
            eprintln!(
                "OUTPUT {rank} {step} {} {}",
                prep.as_nanos(),
                diagnostic.as_nanos()
            );
        }
        let saved = received();
        // Copy only a digest to the other ranks for the serial trace. This
        // small packet is part of the validation harness, outside output.
        let digest = if one_writer {
            if bytes.is_some() != (rank == writer) {
                return Err("unexpected checkpoint recipient".into());
            }
            let l = layout.ok_or("writer needs MPI")?;
            let hash = l.packets(&[writer], |_| {
                let b = bytes.as_ref().ok_or("writer image missing")?;
                Ok(mhd_io::digest(&[b]).to_vec())
            })?;
            let [cells, _, local_cells, remote_cells, _] = if report.event.synchronized {
                [0; 5]
            } else {
                l.last_sparse_rows("output-cells")
                    .ok_or("missing output cells")?
            };
            let [faces, _, local_faces, remote_faces, _] = if report.event.synchronized || !routed {
                [0; 5]
            } else {
                l.last_sparse_rows("output-faces")
                    .ok_or("missing output faces")?
            };
            eprintln!(
                "WRITE {rank} {step} {writer} {cells} {local_cells} {remote_cells} {faces} {local_faces} {remote_faces} {}",
                received() - saved
            );
            if !report.event.synchronized && l.local_face_routes() {
                for stage in ["output-cells", "output-faces"] {
                    if stage == "output-faces" && !routed {
                        continue;
                    }
                    let [count, made, kept, got, sent] =
                        l.last_sparse_rows(stage).ok_or("missing writer traffic")?;
                    let [bytes, dense] = l
                        .last_cell_storage(stage)
                        .ok_or("missing direct writer route")?;
                    eprintln!(
                        "WRITERROUTE {rank} {step} {stage} {count} {made} {kept} {got} {sent} {bytes} {dense}"
                    );
                }
            }
            hash[0]
                .as_slice()
                .try_into()
                .map_err(|_| "bad output digest")?
        } else {
            mhd_io::digest(&[bytes.as_ref().ok_or("missing checkpoint")?])
        };
        let e = report.event;
        let budget = e.budget.into_iter().map(f64::abs).fold(0_f64, f64::max);
        if !(e.min_density > 0.
            && e.min_pressure > 0.
            && report.max_gcl <= 1e-12
            && budget <= 1e-10
            && e.projection_residual <= 1e-9
            && e.rejected_trials == 0)
        {
            return Err("moving owner diagnostic gate".into());
        }
        let first = e.committed_cells > 0 && !e.synchronized && !rebalanced;
        let (count, pending, migration) = match &mut driver {
            Driver::Serial(run) => (
                if e.synchronized { 0 } else { n.pow(3) },
                run.pending_cells(),
                Migration3::default(),
            ),
            Driver::Parallel(run) => {
                let mut m = Migration3::default();
                if variant.is_some() {
                    eprintln!("CLOSE {rank} {step} {window} {}", run.local_commits());
                    if opening && policy.is_some() {
                        let r = run.balance_report().ok_or("missing balance forecast")?;
                        eprintln!(
                            "PLAN {rank} {window} {} {} {} {} {} {} {} {}",
                            r.total,
                            r.local,
                            r.peak,
                            r.previous_peak.unwrap_or(0),
                            r.candidate_peak.unwrap_or(0),
                            r.candidate_changes,
                            r.candidate_peak_changes,
                            r.changed
                        );
                    }
                }
                if stencils && !e.synchronized {
                    let l = layout.ok_or("missing stencil layout")?;
                    for (key, name) in [("GAS", "moving-gas"), ("FOLD", "moving-fold")] {
                        let [n, produced, kept, remote, sent] =
                            l.last_sparse_rows(name).ok_or("missing prediction halo")?;
                        eprintln!("{key} {rank} {step} {n} {produced} {kept} {remote} {sent}");
                    }
                }
                if projection && !e.synchronized {
                    let l = layout.ok_or("no projection layout")?;
                    for (prev, name) in previous.iter_mut().zip([
                        "screen-row",
                        "screen-column",
                        "screen-products",
                        "screen-sum",
                    ]) {
                        let total = l.halo_calls(name);
                        let calls = total - *prev;
                        *prev = total;
                        if calls > 0 {
                            let [n, here, kept, remote, sent] =
                                l.last_sparse_rows(name).ok_or("projection count")?;
                            eprintln!(
                                "SCREEN {rank} {step} {name} {calls} {n} {here} {kept} {remote} {sent}"
                            );
                        }
                    }
                }
                if compare {
                    let [faces, produced, kept, remote, sent] = if routed {
                        layout
                            .and_then(|l| l.last_sparse_rows("moving-face"))
                            .ok_or("missing routed face statistics")?
                    } else {
                        [0; 5]
                    };
                    if let Some([bytes, dense_min]) = layout.and_then(|l| l.last_face_storage()) {
                        eprintln!(
                            "FACEROUTE {rank} {step} {faces} {produced} {kept} {remote} {sent} {bytes} {dense_min}"
                        );
                    }
                    let retained = run.local_face_samples();
                    eprintln!(
                        "ROUTE {rank} {step} {retained} {faces} {produced} {kept} {remote} {sent} {} {}",
                        advanced - before,
                        saved - advanced
                    );
                }
                if first && policy.is_none() {
                    let start = Instant::now();
                    m = run.rebalance()?;
                    elapsed += start.elapsed();
                    let migrated = received();
                    let after = if one_writer {
                        let after = run.checkpoint_on_rank(key, writer)?;
                        layout
                            .ok_or("missing migration layout")?
                            .agree(&[u8::from(bytes == after)])?;
                        after
                    } else {
                        Some(run.checkpoint_bytes(key)?)
                    };
                    if bytes != after {
                        return Err("migration changed the pending ledger".into());
                    }
                    if routed {
                        eprintln!(
                            "MOVE {rank} {step} {} {} {}",
                            run.local_face_samples(),
                            migrated - saved,
                            received() - migrated
                        );
                    }
                }
                (run.local_cells(), run.local_pending_cells(), m)
            }
        };
        let sha = digest;
        let mut hash = String::with_capacity(64);
        for byte in sha {
            write!(&mut hash, "{byte:02x}")?;
        }
        println!(
            "TICK {rank} {step} {count} {pending} {} {} {} {} {} {} {} {} {} {} {} {} {budget} {} {hash}",
            migration.sent,
            migration.received,
            migration.sent_pending,
            e.time,
            e.tick,
            e.ticks,
            e.committed_cells,
            e.committed_faces,
            e.riemann_solves,
            e.min_density,
            e.min_pressure,
            report.max_gcl,
            e.projection_residual
        );
        if finished || (first && stop == "pending") {
            if finished != (stop == "end") {
                return Err("did not encounter a pending owner checkpoint".into());
            }
            let mut write_time = Duration::ZERO;
            if rank == writer {
                let stamp = Instant::now();
                fs::File::create_new(destination)?
                    .write_all(bytes.as_ref().ok_or("missing output bytes")?)?;
                write_time = stamp.elapsed();
            }
            if scaling {
                eprintln!("FILE {rank} {writer} {}", write_time.as_nanos());
            }
            if let Some(l) = layout {
                l.report_halos();
                if potential && scaling {
                    for stage in [
                        "screen-row",
                        "screen-column",
                        "screen-products",
                        "screen-sum",
                    ] {
                        let ([plans, entries, validation, calls, bytes], seconds) =
                            l.halo_profile(stage);
                        eprintln!(
                            "REPEATED {rank} {stage} {plans} {entries} {validation} {calls} {bytes} {seconds:.9}"
                        );
                    }
                }
                if let Some(leader) = l.node_leader() {
                    for stage in ["screen-row", "screen-column"] {
                        let [direct, unique, received, forwarded] =
                            l.vector_bytes(stage).ok_or("missing vector traffic")?;
                        eprintln!(
                            "VECTORS {rank} {leader} {stage} {direct} {unique} {received} {forwarded}"
                        );
                    }
                }
                if compare {
                    eprintln!("OPEN {rank} {initial_bytes}");
                }
            }
            if variant.is_some() {
                eprintln!(
                    "COST {rank} {:.9} {} {} {}",
                    elapsed.as_secs_f64(),
                    peak_kib().unwrap_or(0),
                    layout.map_or(0, |l| l.work.get()),
                    layout.map_or(0, |l| l.bytes_received.get())
                );
            }
            if export && finished {
                let Driver::Parallel(run) = &driver else {
                    return Err("surface audit needs parallel owners".into());
                };
                let l = layout.ok_or("missing collective layout")?;
                let [cells, own] = run.closed_field_storage().ok_or("no owner field")?;
                let before = l.bytes_received.get();
                let started = Instant::now();
                let (_, g, field) = run
                    .collect_closed_field()?
                    .ok_or("missing diagnostic field")?;
                let elapsed = started.elapsed();
                let bytes = l.bytes_received.get() - before;
                let [n, _, _, _, _, _, _, _, cached] = g.surface_routing();
                if field.len() != cells || cached != n || g.try_faces()?.len() != g.face_count() {
                    return Err("unverified surface export".into());
                }
                eprintln!(
                    "EXPORT {rank} {cells} {own} {} {cached} {bytes} {:.9} {}",
                    g.face_count(),
                    elapsed.as_secs_f64(),
                    peak_kib().unwrap_or(0)
                );
            }
            return Ok(());
        }
        opening = e.synchronized;
        window += usize::from(opening);
        rebalanced = (rebalanced || first) && !e.synchronized;
    }
    Err("moving owner event limit".into())
}

fn main() -> Result<()> {
    let mut args = std::env::args().skip(1);
    let kind = args.next().ok_or("expected serial or thread count")?;
    let args = args.collect::<Vec<_>>();
    if kind == "serial" {
        return segment(None, &args);
    }
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let threads = kind
        .parse::<NonZeroUsize>()
        .unwrap_or_else(|_| world.abort(2));
    let team = RankTeam::new(threads).unwrap_or_else(|_| world.abort(2));
    let layout = MpiLayout::new(&world, team, true).with_curve(Curve::PeanoHilbert);
    layout.agree(args.join("\0").as_bytes())?;
    let layout = if args.iter().take(2).any(|s| s == "--peers") {
        layout.with_peer_halos()
    } else {
        layout
    };
    let layout = match args.get(5).map(String::as_str) {
        Some(mode @ ("direct" | "relay")) => layout.with_node_relays(mode == "relay")?,
        _ => layout,
    };
    if args.len() == 1 && args[0] == "--check-ordered-fold" {
        return ordered::check(&layout);
    }
    if let Err(e) = segment(Some(&layout), &args) {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
    Ok(())
}
