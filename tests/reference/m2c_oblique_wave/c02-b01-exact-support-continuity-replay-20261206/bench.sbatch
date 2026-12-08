#!/bin/bash
set -euo pipefail

stage=$1
case_root=$2
cd "$stage"
sha256sum --quiet --strict -c stage.sha256
export PYTHONNOUSERSITE=1 LC_ALL=C OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$stage:$case_root/inputs"
srun --ntasks=1 --cpus-per-task=4 --cpu-bind=cores --kill-on-bad-exit=1 python3 -B -m unittest -v \
  test_geometry3_reference_edges.ExactEdgeTests.test_sub_ulp_corner_cut_volume_and_area \
  test_geometry3_reference_edges.ExactEdgeTests.test_non_simple_pyramid_with_point_and_edge_contacts \
  test_geometry3_reference_edges.ExactEdgeTests.test_unbounded_direction_rejects \
  test_support_continuity.SupportContinuityTests > controls.log 2>&1
exec srun --ntasks=1 --cpus-per-task=4 --cpu-bind=cores --kill-on-bad-exit=1 \
  python3 -B compare_supports.py "$stage" "$case_root"
