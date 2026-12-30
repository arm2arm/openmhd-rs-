# Additional preflight for cross-rank equal keys

Registered before this control. Run the existing
`crates/galaxy-sim/tests/cosmic_ids.rs` reorder fixture through
`openmhd_mpi::peers::run_here` on three MPICH processes, with the
same clock-free forced seam crossings, old-row ties and checkpoint
between two permutations as the [serial control](../PROTOCOL.md).
Require the tag and byte assertions for each record, success from all
three ranks and all six archived hashes printed in
`om26-c2b30idmultib-three-ranks-match-serial.1` from [the previous
manifest](../controls.json). Use the corrected branch's collapsing
motion, the same MPI preflight resource limits, a new empty directory
and a separate independent REANA workflow. No gravity step.
