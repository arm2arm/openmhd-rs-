#!/bin/bash
# C03 Phase 0 on Newton: build, formatting, strict Clippy, the C02 byte-identity
# check, the 8^3 controls and the F02 targets of the Phase 1 ladders.
#
#   sbatch --partition=pilot --nodes=1 --ntasks=1 --cpus-per-task=16 --mem=32G \
#          --time=04:00:00 phase0.sbatch CAMPAIGN TOOLS PROJECT
#
# CAMPAIGN holds source.tar.gz, source.txt and inputs.sha256. TOOLS holds the
# pinned Rust toolchain and the offline Cargo registry. PROJECT holds the
# archived C02 regular fixed and rigid runs.
set -euo pipefail

campaign=$1
tools=$2
project=$3
cd "$campaign"
sha256sum --strict -c inputs.sha256
test ! -e source
mkdir source
tar -xzf source.tar.gz -C source
export PATH="$tools/toolchain/rust/bin:$PATH"
export CARGO_HOME="$tools/cargo" CARGO_NET_OFFLINE=true
export CARGO_TARGET_DIR="$campaign/target" CARGO_BUILD_JOBS="$SLURM_CPUS_PER_TASK"
export LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PROJECT="$project" PY=/opt/ohpc/pub/apps/python-viz/3.12/bin/python3
cd source
srun --ntasks=1 --cpus-per-task="$SLURM_CPUS_PER_TASK" --cpu-bind=cores --kill-on-bad-exit=1 bash -s <<'CHECKS'
set -euo pipefail
checked() {
    local step=$1
    shift
    local status=0
    "$@" >"../$step.stdout" 2>"../$step.stderr" || status=$?
    printf '%s\n' "$status" >"../$step.returncode"
    printf '%s returned %d\n' "$step" "$status"
    if (( status != 0 )); then
        tail -40 "../$step.stdout" "../$step.stderr"
        return "$status"
    fi
}
rustc -Vv
cargo --version
test "$(rustc --version)" = "rustc 1.85.1 (4eb161250 2025-03-15)"
command -v sbatch
"$PY" -c 'import numpy, scipy, sys; print(sys.version, numpy.__version__, scipy.__version__)'
features=(--features moving-mesh/large-geometry-budget)
examples=(--example m2c-alfven --example m2c-c03-initial)
checked format cargo fmt --all -- --check
checked clippy cargo clippy --locked --release -p mhd-vector-pot "${features[@]}" "${examples[@]}" -- -D warnings
checked build cargo build --locked --release -p mhd-vector-pot "${features[@]}" "${examples[@]}"
mkdir ../bin
cp "$CARGO_TARGET_DIR/release/examples/m2c-alfven" "$CARGO_TARGET_DIR/release/examples/m2c-c03-initial" ../bin/
(cd .. && sha256sum bin/m2c-alfven bin/m2c-c03-initial > binaries.sha256)

# The C02 regular fixed and rigid 8^3 and 16^3 projected-initial periods must
# be reproduced byte for byte by the new m2c-alfven before any C03 run.
mkdir ../identity
for archived in \
    c02-regular-fixed-projected-20261208/n8-standing c02-regular-fixed-projected-20261208/n8-travelling \
    c02-regular-fixed-projected-20261208/n16-standing c02-regular-fixed-projected-20261208/n16-travelling \
    c02-regular-rigid-coarse-and-calibration-20261206/n8-standing \
    c02-regular-rigid-coarse-and-calibration-20261206/n8-travelling \
    c02-regular-rigid-coarse-and-calibration-20261206/n16-standing \
    c02-regular-rigid-coarse-and-calibration-20261206/n16-travelling; do
    family=${archived%%/*}
    case "$family" in *fixed*) frame=fixed ;; *) frame=rigid ;; esac
    folder="../identity/$frame-${archived##*/}"
    mkdir "$folder"
    cp "$PROJECT/$archived/catalog.txt" "$PROJECT/$archived/case.json" "$PROJECT/$archived/result.json" "$folder/"
    (
        cd "$folder"
        readarray -t args < <("$PY" -c 'import json; print("\n".join(json.load(open("case.json"))["args"]))')
        start=$(date +%s.%N)
        status=0
        "$PWD/../../bin/m2c-alfven" "${args[@]}" > stdout.raw 2> stderr.txt || status=$?
        stop=$(date +%s.%N)
        expected=$("$PY" -c 'import json; print(json.load(open("result.json"))["stdout_sha256"])')
        measured=$(sha256sum stdout.raw | cut -c1-64)
        "$PY" - "$status" "$start" "$stop" "$expected" "$measured" "${args[@]}" > identity.json <<'PY'
import json, sys
status, start, stop, expected, measured, *args = sys.argv[1:]
json.dump(dict(args=args, returncode=int(status), seconds=float(stop) - float(start),
               archived_stdout_sha256=expected, stdout_sha256=measured,
               identical=int(status) == 0 and expected == measured), sys.stdout, sort_keys=True, indent=2)
print()
PY
        printf '%s %s\n' "${PWD##*/}" "$measured"
        test "$status" = 0
        test "$expected" = "$measured"
        rm stdout.raw
    )
done

# F02 targets: 8^3 for the controls and every ladder level of Phase 1.
export PYTHONPATH="$PWD/benchmarks/m2/c03:$PWD/benchmarks/m2/advection:$PWD/benchmarks/m2/alfven:$PWD/scripts:$PWD/reana"
mkdir ../targets
for n in 8 16 32; do
    for field in sphere tube_z; do
        checked "targets-$field-$n" "$PY" -B benchmarks/m2/c03/f02_targets.py "$field" "$n" "../targets/$field-$n"
    done
done
mkdir ../controls ../controls/targets
cp -r ../targets/sphere-8 ../targets/tube_z-8 ../controls/targets/
checked controls "$PY" -B benchmarks/m2/c03/check_projected_controls.py ../bin/m2c-c03-initial ../controls/targets
cp ../controls.stdout ../controls/controls.json
"$PY" -c 'import json, sys; d = json.load(open("../controls/controls.json")); sys.exit(0 if d["passed"] else 1)'
checked remap-tests "$PY" -B -m unittest \
    test_voronoi_cartesian_remap.VoronoiRemapTests.test_rest_frame_endpoint_is_translated_and_boosted_exactly \
    test_voronoi_cartesian_remap.VoronoiRemapTests.test_reads_projected_rest_frame_origin_and_rejects_boosted_meshes \
    test_c03_reviews
(cd .. && sha256sum --quiet --strict -c binaries.sha256)
echo "phase 0 passed"
CHECKS
