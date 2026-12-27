# How to repeat the two magnetic input checks

Use Rust 1.101.0 on x86-64 Linux, the locked workspace and
`CARGO_PROFILE_RELEASE_LTO=off`. See [the registration](PROTOCOL.md).
Build `cargo build --release --locked -p galaxy-sim --example wind-disc`
at each source below. Call the earlier fivefold driver `original` and
the magnetic input driver under test `disc`.

| Source | SHA-256 of executable |
|---|---|
| fe362cd2fdb14c0795dd5f079c48c119c42482c8 | 1808b01b2d0a69d1426feb697ded8cd4169859f994375d6bd171f3d300f21ae3 |
| 2d1e06cd5d6a1e589798f0f6b8c3d9889eafe559 | ab1c27d2833c231d779d1d136e1b45f354b910f438872352882cd11939b6c221 |
| 859126807e3d3ce65efd3091a386702d5b0147bf | 7782f54bc6e3a9b9de483437b10c209dc24b446dc46e429dd20f6027011cd13f |

Use the same pinned runtime image digest as the [fivefold controls](../fivefold/evidence.json).
Each revision has seven independent REANA controls. Each asks for one CPU
and 4 GiB with one Rayon thread and one test thread. Compile with
`cargo test --release --locked -p galaxy-sim --test magnetic_start --example wind-disc --no-run`.
Run each executable once per case with `--exact NAME --nocapture`. The two
control files map the workflow names to SHA-256 digests of the test output.
The invalid-input workflow of the second revision remained created after
a failed upload. After verifying the file listing, only the missing wrapper
was uploaded and the same workflow was started.

| Target | Case |
|---|---|
| magnetic_start | peak_and_physical_energy |
| magnetic_start | finite_difference_curl_and_compact_support |
| magnetic_start | real_cells_are_bound_by_identity_and_the_hydro_state_is_unchanged |
| magnetic_start | invalid_scales_geometry_epoch_and_cell_ids_are_rejected |
| wind-disc | tests::exact_fivefold_sampling |
| wind-disc | tests::distinct_sample_and_archive_options |
| wind-disc | galaxy::options::tests::wind_flags_are_required_together_and_preserve_positional_arguments |

After the controls pass, submit [initial.sh](initial.sh) once for
`thermal` and once for `kinetic` in separate fresh REANA workspaces
with 16 CPUs and 16 GiB each. Both binary files must match the specified
hashes. The shell checks a swapped prescription, a damaged input and
immutability of the original checkpoint. The driver requires the exact
archived digest and a full decode and re-encode. These jobs stop at t = 0.

The output starts with `MWseed01`, the raw 32-byte input SHA-256, four
little-endian binary64 values (R and H in kpc, peak in μG, tesla per
code unit), and the little-endian u64 number of cells. Each cell has
two little-endian u64 values (namespace 1 and persistent ID counter),
then four little-endian binary64 values (three potential components and
the cleaning scalar). The payload hash reported by the driver covers
only these cell rows. The last 32 bytes are SHA-256 of the entire
preceding file, including the input digest. File hashes differ between
feedback modes because their input checkpoints differ. The cell payload
must agree exactly. Never load a seed file as an evolved checkpoint.
