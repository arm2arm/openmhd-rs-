#!/bin/bash
set -euo pipefail
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 RUST_TEST_THREADS=1
chmod +x budget
sha256sum budget
cat /sys/fs/cgroup/memory.max
export OPENMHD_LAYERED_BODIES=8d52ab3d96039b1982f536bf87d4eeedcc348fdbbc6b13b0c7c10cf336251867
export OPENMHD_LAYERED_GAS=5e9a8dcef111a2ec266bf0e64b4317a837472c71d153d11844f4cf50377efdfd
timeout 1800 ./budget --ignored --exact models::graded::readiness::layered_atmosphere_budget --nocapture --test-threads=1
