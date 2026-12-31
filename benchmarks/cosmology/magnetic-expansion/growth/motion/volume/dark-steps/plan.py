"""One independent expansion history per key. S denotes the parent step count."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = "1547374ea618c794de7494097efee01b0889959c"
ETA = 1.9e-8
GRID = "planes-volume"
MODES = ("common", "base", "half", "quarter", "reference")
RUST = {
    "cosmology":[
        "block::component::tests::faster_clock_owns_each_reciprocal_pair",
        "block::component::tests::common_bin_matches_four_unfused_steps",
        "block::component::tests::reject_bad_acceleration_inventory_or_interval",
        "block::tree_crossings::opened_mixed_clock_matches_direct_pair_coverage",
        "split::tree::tests::bins_cover_each_unordered_pair_once_and_preserve_reciprocity",
    ],
    "expanding-guide":[
        "clock::tests::dark_clock_only_for_explicit_volume_request",
        "clock::tests::split_retains_only_parent_forces_and_matches_common_step",
        "clock::tests::adaptive_mixed_live_restart_and_policy_rejection",
        "clock::tests::rejected_dark_step_restores_magnetic_slab",
        "volume::tests::volume_settings",
        "volume::tests::volume_reject_nonplanar",
        "volume::tests::volume_dark_pair_split",
        "volume::tests::volume_resume_motion",
        "volume::tests::volume_uniform_step",
    ],
}


def specs(controls):
    modes = ("stock",) if controls else MODES
    runs = {}
    for steps in (32,64):
        for mode in modes:
            if mode=="stock":
                flags = []
            elif mode in ("common","reference"):
                flags = ["--dark-uniform","0" if mode=="common" else "5"]
            else:
                eta = ETA*(32/steps)**2/4**("base","half","quarter").index(mode)
                flags = ["--dark-adaptive",str(eta),"8"]
            runs[f"{mode}-{steps}"] = [*flags,"--"+GRID,"warm-guide","8",str(steps)]
    if controls:
        for name in ("guide","zero"):
            runs[f"null-{name}"] = ["--dark-adaptive",str(ETA),"8","--"+GRID,name,"32"]
    return runs
