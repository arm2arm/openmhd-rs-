#!/bin/bash
set -euo pipefail
export MKL_NUM_THREADS=1
echo 28fb1e2e2783698c55f4b44badb8f0fabc93a4e1
echo 8eaf77fbaff250f8b73413894e65cfb415a98d6d00e450c6c822f919271863a0
sha256sum galaxy_sim
chmod +x galaxy_sim
ldd ./galaxy_sim > libs; if grep -Fq "not found" libs; then exit 2; fi
./galaxy_sim --list > inventory
grep -Fx 'models::layered::tests::inner_buffer_has_twenty_eight_positive_slabs: test' inventory
grep -Fx 'models::layered::tests::fractional_edge_does_not_create_a_sliver: test' inventory
grep -Fx 'models::layered::tests::exact_cost_or_rejection_before_sampling: test' inventory
sha256sum layered
chmod +x layered
ldd ./layered > libs; if grep -Fq "not found" libs; then exit 2; fi
./layered --list > inventory
grep -Fx 'invalid_start_does_not_change_any_population: test' inventory
sha256sum full
chmod +x full
ldd ./full > libs; if grep -Fq "not found" libs; then exit 2; fi
./full --list > inventory
grep -Fx 'whole_sample_preflight: test' inventory
echo verified
