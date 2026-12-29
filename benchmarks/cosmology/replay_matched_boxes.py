"""Reproduce the registered C1 verdicts from the original reduced epoch reports."""

import argparse
from functools import lru_cache, partial
import io
import json
import math
from pathlib import Path
import subprocess
import tarfile

from matched_box_metrics import compare_halo_bins, compare_power_statistics, independent_mode_groups, pin


ARCHIVE_REVISION = "3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af"
REFERENCE = "tests/reference/c1_periodic_dark_matter"
BOX32 = f"{REFERENCE}/3ebd072099/matched-box32"
BOX64 = f"{REFERENCE}/6542b4e3b/matched-box64-slurm"
BOX32_ARCHIVE = "independent-epoch-results.tar.gz"
VERIFICATION = "verification.json"
BOX64_PROTOCOL = "resolved-protocol.json"


# Original blob identities at ARCHIVE_REVISION, including the two receipts
# which anchor all downstream checks. No history-dependent path is accepted.
ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "tests/reference/c1_nonlinear_clock/matched-3dc41ea718.tar.gz"
BUNDLE_SHA256 = "d27a4a7219f2c0a544fcf755a1a8e99352037125a6c0cfe3ceb4537c267db587"
FULL32 = f"{BOX32}/{BOX32_ARCHIVE}"
BLOB_SHA256 = {
    f"{BOX32}/{VERIFICATION}": "7dabd9400601ed263b48b91b20f9c027b6d9cd26abfde17a86570a6af506fff7",
    FULL32: "57a12b39407fb27156c79701e035a260793e0c717ae3a4787641cd7ff4091722",
    f"{BOX64}/{VERIFICATION}": "6ad0a74557ac554f57347c0d34f95f4e18e493750a5ffff2cbbe7519c3f339a4",
    f"{BOX64}/{BOX64_PROTOCOL}": "de6e2b07dc986cfd54acf0fc10ed5eed48f456705a2d2dec93c67f40b5ddf681",
    f"{BOX64}/epoch-1.json": "931e7b6d2c6fa4b20dc42edd1076da106d049834ae63b2928fa6bc09a4a3d618",
    f"{BOX64}/epoch-2.json": "ab3229882700bcad4e938c082b53569aa93f9b0b2d674d97a7ec108534d6272e",
    f"{BOX64}/epoch-3.json": "c9b96cf37858f4859abe1b7f943c6e52e34d407bed76387d609c1a04af49c47c",
}
MEMBERS32 = ["validation.json", *(f"epoch-{i}/outputs/review.json" for i in range(1, 4))]


class SelectedMembersOnly(FileNotFoundError):
    """The portable bundle deliberately omits the original 32³ workflow archive."""


@lru_cache(maxsize=1)
def bundled_files():
    raw = BUNDLE.read_bytes()
    require(pin(raw)["sha256"] == BUNDLE_SHA256, "Matched-box bundle digest mismatch")
    expected = (BLOB_SHA256.keys() - {FULL32}) | {f"{BOX32}/selected/{name}" for name in MEMBERS32}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        require(sorted(archive.getnames()) == sorted(expected)
                and all(member.isfile() for member in archive), "Unexpected matched-box bundle contents")
        return {name: archive.extractfile(name).read() for name in expected}


def git_blob(path, *, source="auto"):
    """Read only the seven pinned Git paths. A missing object can use the local bundle."""
    require(path in BLOB_SHA256 and source in ("auto", "git", "bundle"), "Unknown archive request")
    data = None
    if source != "bundle":
        try:
            result = subprocess.run(
                ["git", "--no-replace-objects", "-C", str(ROOT), "show", f"{ARCHIVE_REVISION}:{path}"],
                capture_output=True, check=False,
            )
        except FileNotFoundError:
            result = None
        if result is not None and result.returncode == 0:
            data = result.stdout
        elif source == "git":
            raise ValueError(f"Could not read {path} at {ARCHIVE_REVISION} from Git")
    if data is None:
        if path == FULL32:
            raise SelectedMembersOnly(path)
        data = bundled_files()[path]
    require(pin(data)["sha256"] == BLOB_SHA256[path], f"Wrong archived bytes for {path}")
    return data


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verified_json(data, receipt, name):
    require(pin(data) == receipt, f"Archived bytes differ from the receipt for {name}")
    return json.loads(data)


def tar_json(archive, name, receipts):
    member = archive.getmember(name)
    require(member.isfile() and member.size == receipts[name]["bytes"],
            f"Wrong archive member type or size for {name}")
    with archive.extractfile(member) as stream:
        return verified_json(stream.read(), receipts[name], name)


def replay_box32(read_blob):
    summary = json.loads(read_blob(f"{BOX32}/{VERIFICATION}"))
    evidence = summary["evidence"]
    require(evidence["name"] == BOX32_ARCHIVE and evidence["sha256"] == BLOB_SHA256[FULL32],
            "Unexpected 32³ archive receipt")
    try:
        data = read_blob(FULL32)
    except SelectedMembersOnly:
        # Keep the original member hashes. The reduced bundle is never passed
        # off as a copy of the complete workflow archive.
        files = bundled_files()
        records = [verified_json(files[f"{BOX32}/selected/{name}"], evidence["members"][name], name)
                   for name in MEMBERS32]
    else:
        require(pin(data) == {key: evidence[key] for key in ("bytes", "sha256")},
                "The 32³ report archive does not match its receipt")
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            records = [tar_json(archive, name, evidence["members"]) for name in MEMBERS32]
    protocol, *reports = records
    require(reports == [epoch["verdict"] for epoch in summary["epochs"]],
            "The 32³ epoch reports disagree with the published verification")
    result = replay_campaign(protocol, reports, 32, summary["matched_gate_passed"])
    require(result["power_passed"] == summary["all_registered_power_passed"]
            and result["haloes_passed"] == summary["registered_haloes_passed"],
            "The 32³ aggregate verdict differs from the published verification")
    return result


def replay_box64(read_blob):
    summary = json.loads(read_blob(f"{BOX64}/{VERIFICATION}"))
    protocol = verified_json(read_blob(f"{BOX64}/{BOX64_PROTOCOL}"),
                             summary["resolved_protocol"], BOX64_PROTOCOL)
    reports = []
    for epoch in summary["epochs"]:
        name = epoch["path"]
        report = verified_json(read_blob(f"{BOX64}/{name}"), epoch["report"], name)
        require(all(report[key] == epoch[key] for key in
                    ("scale_factor", "power_passed", "haloes_passed")),
                f"The 64³ {name} disagrees with the published verification")
        reports.append(report)
    result = replay_campaign(protocol, reports, 64, summary["matched_gate_passed"])
    require(result["power_comparisons"] == summary["power_comparisons"]
            and reports[-1]["halo_tests"] == summary["final_halo_tests"],
            "The 64³ aggregate results differ from the published verification")
    return result


def replay_campaign(protocol, reports, side, expected_verdict):
    require(protocol["particles"] == side**3, f"Wrong particle count for the {side}³ box")
    power_policy = protocol["power"]
    edges = power_policy["mode_edges"]
    mode_counts = list(map(len, independent_mode_groups(edges)))
    expected_poisson = protocol["box_length_mpc_over_h"]**3 / protocol["particles"]
    require(len(reports) == len(protocol["scale_factors"]), f"Wrong epoch count for the {side}³ box")
    epochs = [
        replay_epoch(protocol, report, index, scale_factor, mode_counts, expected_poisson)
        for index, (report, scale_factor) in enumerate(
            zip(reports, protocol["scale_factors"]), start=1
        )
    ]
    power = [row for epoch in epochs for row in epoch["power"] if row["passed"] is not None]
    haloes = [row for epoch in epochs for row in epoch["haloes"]]
    require(bool(power) and bool(haloes), f"The {side}³ campaign needs power and halo checks")
    power_passed = all(row["passed"] for row in power)
    haloes_passed = all(row["passed"] for row in haloes)
    verdict = power_passed and haloes_passed
    require(verdict == expected_verdict, f"The {side}³ verdict differs from the published verdict")
    comparisons = {}
    for name in power_policy["comparisons"]:
        rows = [row for row in power if row["comparison"] == name]
        if rows:
            comparisons[name] = dict(
                bands=len(rows), passed=sum(row["passed"] for row in rows),
                maximum_relative_difference=max(row["relative_difference"] for row in rows),
            )
    return dict(particles_per_side=side, box_length_mpc_over_h=protocol["box_length_mpc_over_h"],
                power_passed=power_passed, haloes_passed=haloes_passed,
                matched_gate_passed=verdict, power_comparisons=comparisons, epochs=epochs)


def replay_epoch(protocol, report, index, scale_factor, mode_counts, expected_poisson):
    require(report["schema"] == "openmhd-c1-matched-epoch-review-v1"
            and report.get("scope", "matched") == "matched"
            and report["input"]["epoch_index"] == index
            and report["scale_factor"] == scale_factor
            and math.isclose(report["poisson_power"], expected_poisson, rel_tol=1e-14),
            f"Unexpected archived epoch, scope or Poisson level at a={scale_factor}")
    power = replay_power(report, protocol["power"], mode_counts)
    haloes = replay_haloes(report, protocol)
    require(all(row["passed"] is not False for row in power) == report["power_passed"]
            and (all(row["passed"] for row in haloes) if haloes else None)
            == report["haloes_passed"],
            f"Recomputed epoch verdict differs at a={scale_factor}")
    return dict(scale_factor=scale_factor, power=power, haloes=haloes)


def replay_power(report, policy, mode_counts):
    require(set(report["powers"]) == set(policy["comparisons"]), "Wrong power comparison set")
    rows = []
    edges = policy["mode_edges"]
    for name, limits in policy["comparisons"].items():
        bands = report["powers"][name]
        require(len(bands) == len(mode_counts), f"Wrong power band count for {name}")
        for index, (n, band) in enumerate(zip(mode_counts, bands)):
            derived = compare_power_statistics(n, band["candidate_power"], band["reference_power"],
                                               band["cross_power"], report["poisson_power"],
                                               policy, limits)
            bounds = [edges[index], edges[index + 1]]
            require(derived == band, f"Archived power metrics disagree for {name}, modes {bounds}")
            reasons = []
            if derived["passed"] is False:
                if n < policy["min_independent_modes"]:
                    reasons.append("too few modes")
                if band["reference_power"] <= policy["min_reference_to_poisson_ratio"] * report["poisson_power"]:
                    reasons.append("reference below the power resolution threshold")
                if band["relative_difference"] is None or band["relative_difference"] > limits["relative_power_limit"]:
                    reasons.append("relative power error")
                if band["coherence"] is None or band["coherence"] < limits["coherence_min"]:
                    reasons.append("low coherence")
            rows.append(dict(comparison=name, mode_bounds=bounds, reasons=reasons, **derived))
    return rows


def replay_haloes(report, protocol):
    policy = protocol["haloes"]
    comparisons = protocol["power"]["comparisons"]
    if report["scale_factor"] != policy["comparison_scale_factor"]:
        require(report["halo_tests"] is None, "Unexpected halo tests at an unregistered epoch")
        return []
    expected = {}
    rows = []
    for name in ("gadget_time", "rust_time", "matched"):
        pair = comparisons[name]
        candidate = report["haloes"][pair["candidate"]]
        reference = report["haloes"][pair["reference"]]
        expected[name] = compare_halo_bins(candidate, reference, protocol)
        for lower, derived in expected[name].items():
            bounds = [reference["bins"][lower][key] for key in ("low", "high")]
            reasons = []
            if derived["radius_in_fine_mesh_cells"] < policy["min_radius_in_fine_mesh_cells"]:
                reasons.append("halo size below mesh resolution")
            if derived["reference"] < policy["min_reference_groups_per_bin"]:
                reasons.append("too few reference haloes")
            if abs(derived["candidate"] - derived["reference"]) > derived["count_limit"]:
                reasons.append("halo count difference")
            rows.append(dict(comparison=name, particle_count_bounds=bounds, reasons=reasons, **derived))
    require(expected == report["halo_tests"], "Recomputed halo metrics differ from archived tests")
    return rows


def print_campaign(campaign):
    verdict = "PASS" if campaign["matched_gate_passed"] else "FAIL"
    print(f"{campaign['particles_per_side']}³ particles — archived C1 verdict {verdict} reproduced")
    for epoch in campaign["epochs"]:
        scale = epoch["scale_factor"]
        for row in epoch["power"]:
            if row["passed"] is False:
                low, high = row["mode_bounds"]
                reasons = ", ".join(row["reasons"])
                print(f"  a={scale:.6g}  power  {row['comparison']}  k/k_f {low}–{high}  {reasons}")
        for row in epoch["haloes"]:
            if not row["passed"]:
                low, high = row["particle_count_bounds"]
                counts = f"{row['candidate']} vs {row['reference']} groups"
                reasons = ", ".join(row["reasons"])
                print(f"  a={scale:.6g}  halo   {row['comparison']}  {low}–{high} particles  {counts}  {reasons}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="include all derived bin metrics as JSON")
    parser.add_argument("--source", choices=("auto", "git", "bundle"), default="auto",
                        help="read Git objects, bundled reports, or Git with a missing-object fallback")
    args = parser.parse_args()
    read_blob = partial(git_blob, source=args.source)
    try:
        campaigns = [replay_box32(read_blob), replay_box64(read_blob)]
    except (KeyError, OSError, TypeError, ValueError, tarfile.TarError) as error:
        parser.exit(1, f"C1 archive replay failed: {error}\n")
    if args.json:
        print(json.dumps(dict(archive_revision=ARCHIVE_REVISION, campaigns=campaigns),
                         indent=2, allow_nan=False))
    else:
        for campaign in campaigns:
            print_campaign(campaign)


if __name__ == "__main__":
    main()
