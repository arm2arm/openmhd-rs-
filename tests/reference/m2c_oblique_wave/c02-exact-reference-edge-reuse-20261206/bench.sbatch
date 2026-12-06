#!/bin/bash
set -euo pipefail

stage=$1
coarse=$2
fine=$3
cd "$stage"
sha256sum --quiet --strict -c inputs.sha256

export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
for mode in baseline candidate; do
  PYTHONPATH="$stage/$mode:$stage/source" python3 -B -m unittest -v \
    test_geometry3_reference_edges.ExactEdgeTests.test_non_simple_pyramid_with_point_and_edge_contacts \
    test_geometry3_reference_edges.ExactEdgeTests.test_unbounded_direction_rejects \
    test_wave_evolution.WaveEvolutionTests.test_fixed_cartesian_cells_match_all_certified_periodic_faces \
    test_jitter_reference.JitterCoverTests > "controls-$mode.log" 2>&1
done
runs=(baseline candidate candidate baseline)
for i in "${!runs[@]}"; do
  mode=${runs[$i]}
  PYTHONPATH="$stage/$mode:$stage/source" python3 -B measure.py "$stage" "$mode" "$coarse" "$fine" > "timing-$i.json"
done
python3 -B reduce.py
