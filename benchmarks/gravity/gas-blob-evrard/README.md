# 100-cell Evrard-style periodic collapse

> **Historical experiment.** See [archive scope and source recovery](ARCHIVE.md) before using these scripts. The visualization is disputed and the full collapse remains unvalidated.

The [frozen protocol](FREEZE.md) defines the model, physical reference, acceptance criteria and `t=3` endpoint. [Exact registration](registration.json) · [Frozen initial generators](sites.txt)

The benchmark uses periodic particle-mesh gravity and the existing certified ALE update on 100 persistent irregular Voronoi generators. The archived [initial state](evidence/20261211/team-build/initial.txt) has 748 shared faces, all oblique by the registered normal test. All 100 cells have other than six incidences. The measured initial temperature is 1,000 K throughout. The serial and explicit-team Linux binaries reproduce the initial geometry and state records byte for byte.

## Indexed pilot through t=0.2

The separately registered six-hour execution completed the t=0.2 pilot in 1,253.966 s. It passed all 21 scientific checks, with seven independently corroborated face changes. The measured projection with headroom exceeded the long job's 17,880 s allowance by 2,810.444 s. The t=3 workflow remained unsubmitted. [Pilot result, timing, and reproduction commands](SIX_HOUR_RESULT.md)

## Original pilot attempts

The longest archived evolution reached `t=0.125` (1,186 years) in 728.733 s inside the 16-thread executable, excluding queue and compilation. The next completed macro reached `t=0.1364411552` at 735.409 s. The workflow's 900 s cap stopped the third certified event window before another complete macro or snapshot. The registered `t=0.2` completion gate remains open. All registered geometry, motion, positivity and conservation checks pass on the archived prefix. [Prefix verdict](evidence/20261211/pilot-team16/verdict.json) · [Raw timing](evidence/20261211/pilot-team16/timing.json)

The first certified event window produced a face at `t=0.05009192047`. It completed at `t=0.06176582020` after 258 microsteps and 323.087 s of wall time, including certification and both gravity kicks. The second window recorded a face loss at `t=0.07676145329` and completed at `t=0.08668820964` after another 258 microsteps and 318.914 s. Independent periodic triangulation matched the face counts on every archived frame and identified the added pair (56, 70) and the removed pair (51, 79), both in the primary image. [Independent periodic adjacency](evidence/20261211/pilot-team16/neighbors.json)

Through the last archived frame, the maximum relative mass, source-adjusted momentum, gas-energy-minus-work and corrected swept-volume residuals are 1.32e-15, 1.11e-17, 1.27e-15 and 1.45e-13. The minimum stage density, pressure and temperature are 9.9998e-5, 3.3332e-6 and 905.46 K. The central mean temperature increased to 1,027.06 K and the outer-cloud mean radial velocity reached −0.07354 in code units, or −0.758 km/s.

The `t=3` case was gated out. Its 2,700 s projected limit requires a completed `t=0.2` pilot in at most 180 s. Either of the two measured event windows alone exceeds that time, even at 16 threads. The source of the dominant cost is repeated certified endpoint geometry and physical Heun updates at the native event knots. The archived interval ends before the reference profile time `t=0.8`. Bounce and outward shock resolution remain unmeasured.

The measured throughput at the timeout, including time spent in the unfinished third window, linearly projects about 19,792 s to t=3. This estimate uses the last accepted macro time and serves as a runtime diagnostic. The [bounded first-event replay](EVENT_PROFILE.md) distinguishes tessellation from operator construction and the physical update.

| Executing threads | Wall time through t=0.05 | Median smooth macro | Latest archived time | Executable wall time |
| ---: | ---: | ---: | ---: | ---: |
| [1](evidence/20261211/pilot-serial/timing.json) | 436.006 s | 70.516 s | 0.050 | 900.061 s |
| [2](evidence/20261211/pilot-team2/timing.json) | 247.454 s | 39.947 s | 0.050 | 900.044 s |
| [16](evidence/20261211/pilot-team16/timing.json) | 41.872 s | 6.505 s | 0.125 | 900.141 s |

All three case executables ended at their wall timeout (status 124). Their accepted frame, budget and cell records agree byte for byte through t=0.05. The one-thread and two-thread attempts observed the first face birth inside the private branch and timed out before publishing the macro. In the 16-thread attempt, the third window planned 749 witnesses in 44.276 s and last reported its private time at 0.1405264217. The published movie contains six accepted states, with a total of 48 encoded frames. The maximum relative slice area error was 2.22e-16, and the full H.264 stream decoded successfully. [Slice verification and movie digest](evidence/20261211/pilot-team16/slice-verification.json)

## REANA provenance

| Workflow | Identifier | Purpose |
| --- | --- | --- |
| `gas-blob-evrard-v1-20261211-build.1` | `eb70de8b-baa5-4741-b6a1-624d07d0935b` | Build and 1-thread initial geometry at source `de00a36c` |
| `gas-blob-evrard-v1-20261211-pilot.1` | `a6065284-c246-4c92-a9ff-d5e1d47fe85b` | Original pilot. A Kubernetes CPU declaration alone leaves the original Rust entry point serial. |
| `gas-blob-evrard-team-20261211-build.1` | `4612a2bf-dcf0-412c-b011-00f2ddfafe5e` | Build and explicit 2-thread initial geometry at source `0b1e3fb8` |
| `gas-blob-evrard-team-20261211-pilot.1` | `0852b298-5fd8-4e9e-a2b9-45f416bc690c` | Matched experiment with an explicit 2-thread team |
| `gas-blob-evrard-team16-20261211-pilot.1` | `7cc91587-1e29-45a0-ba3d-f9d256c32032` | Same explicit-team binary with the [frozen 16-thread allocation](team16.json) |
| `gas-blob-evrard-v1-20261211-checks.1` | `29609072-bf5a-4789-a90d-4d8a487e5053` | Workspace Clippy passed. The workspace test command reached its 600 s deadline. |
| `gas-blob-evrard-v1-20261211-source-test.1` | `fad2668e-d475-4b85-8cf9-c83bf6f2583d` | The targeted irregular-mesh gravity-kick and motion-guard regression passed. |

The initial build and each case have their own workflow. The resource-only calibration keeps the same model, binary, step algorithm, numerical gates and case wall limits. An explicit Rayon pool places the physics calls inside the declared team. Frozen inputs, executable digests and command receipts are under [evidence/20261211](evidence/20261211).

## Reproduce the explicit-team cases

```sh
packet=benchmarks/gravity/gas-blob-evrard
dir=/tmp/openmhd-evrard-team-20261211
stem=gas-blob-evrard-team-20261211
python3 "$packet/reana.py" "$dir" "$stem" build
python3 "$packet/reana.py" "$dir" "$stem" pilot

team_dir=/tmp/openmhd-evrard-team16-20261211
team_stem=gas-blob-evrard-team16-20261211
mkdir -p "$team_dir"
ln -s "$dir/build" "$team_dir/build"
python3 "$packet/reana.py" "$team_dir" "$team_stem" pilot --resources "$packet/team16.json"
```

The two pilot submissions can run concurrently once the build succeeds. The exact build source for the measured runs is `0b1e3fb8`. Use a fresh directory and workflow name for new submissions. The output stream contains wrapped generator positions, winding vectors, centroids, volumes, mass, density, pressure, temperature and velocity. Each scheduled frame follows both gravity half-kicks for its completed macro interval. A topology log may also include private microsteps past the last archived accepted state.

```sh
python3 "$packet/check.py" "$team_dir/pilot/outputs/stdout.txt" > "$team_dir/pilot/verdict.json"
python3 "$packet/timing.py" "$team_dir/pilot/outputs" > "$team_dir/pilot/timing.json"
uv run --no-project --python 3.9 --with scipy==1.13.1 \
  python "$packet/neighbors.py" "$team_dir/pilot/outputs/stdout.txt" > "$team_dir/pilot/neighbors.json"
python3 "$packet/render.py" "$team_dir/pilot/outputs/stdout.txt" "$team_dir/pilot/verdict.json" /path/to/media
```

The native certified event path validates positive physical face samples. The separate triangulation corroborates the periodic face inventory from archived coordinates. The renderer clips the actual three-dimensional distance inequalities in the central plane and verifies polygon coverage and the entire MP4 decode.

The bounded workspace and source checks were submitted with:

```sh
python3 "$packet/reana.py" /tmp/openmhd-evrard-20261211 gas-blob-evrard-v1-20261211 checks
python3 "$packet/reana.py" /tmp/openmhd-evrard-20261211 gas-blob-evrard-v1-20261211 source-test
```

The source-test receipt hashes the uncompressed log. Its gzip archive (site record held locally) preserves the original bytes.
