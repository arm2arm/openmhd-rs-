# Indexed Evrard pilot through t=0.2

The indexed REANA pilot reached t=0.2, or 1.90 kyr, with 100 persistent moving Voronoi cells. All 21 registered scientific checks passed. The measured wall time exceeded the performance prerequisite for launching t=3 under the six-hour plan, and t=3 remained unsubmitted. The original 180 s pilot and 2,700 s projection failure records retain their historical verdicts. [Frozen execution plan](SIX_HOUR_PLAN.md) · [Scientific verdict](evidence/20261211/six-hour/pilot/verdict.json) · [Launch decision](evidence/20261211/six-hour/decision.json)

## Geometry and gas evolution

All nine accepted snapshots retained 100 cells with positive volumes. Every sampled shared face was oblique by the registered normal test and all cells had other than six incidences. The largest periodic generator displacement was 0.01493 cloud radii. Independent periodic triangulation recovered the native face inventory at every output and corroborated seven face changes, from 748 faces initially to 749 at t=0.2. The canonical pilot records reproduced the prior indexed replay through t=0.075 and the original all-pairs pilot through t=0.125 byte for byte. [Periodic adjacency](evidence/20261211/six-hour/pilot/neighbors.json) · [Accepted states and topology log](evidence/20261211/six-hour/pilot/stdout.txt) · [Prefix digests](evidence/20261211/six-hour/decision.json)

At t=0.2 the mass-weighted radial velocity in the outer cloud was −0.11571 in code units, or −1.19 km/s. The central mean temperature increased from 1,000 K to 1,071.11 K, and the hottest cell reached 1,098.47 K. Stage minima were 9.99983e-5 for density, 3.33324e-6 for pressure and 883.64 K for temperature. Integrated gravity work was 0.00592086 in code energy units. The tracked mass, source-adjusted momentum, gas-energy-minus-work and geometric conservation residuals reached at most 1.54e-15, 2.49e-17, 1.55e-15 and 1.61e-13, respectively. The reference profile at t=0.8, bounce and outward shock remain unmeasured. [Radial profiles and accumulated budgets](evidence/20261211/six-hour/pilot/verdict.json)

The MP4 uses the physical central xy section of each accepted state. At a fixed z the three-dimensional Euclidean distance reduces to a planar power distance, with the squared out-of-plane distance included. The renderer accounts for periodic images and clips all 46 contributing polygons per saved state. Maximum relative area error was 2.22e-16 and the full 54-frame H.264 stream decoded successfully. [Renderer](render.py) · [Slice and MP4 verification](evidence/20261211/six-hour/pilot/slice-verification.json)

## Runtime and launch decision

The pilot executor ran from 2026-12-11 22:43:20.334 UTC to 23:04:14.300 UTC. Its measured 1,253.966 s excludes queue and build. The 24 accepted macro intervals included seven event intervals covering 1,853 witnessed microsteps. Median macro wall time was 167.753 s with event resolution and 6.399 s on the smooth branch. The final macro from t=0.197055 to t=0.2 needed another 172.728 s and certified a face birth. [Executor receipt](evidence/20261211/six-hour/pilot/run.json) · [Per-macro timing](evidence/20261211/six-hour/pilot/timing.json)

The cold-start extrapolation to t=3 is 18,809.495 s. Applying the frozen 10% headroom gives 20,690.444 s, against an allowance of 17,880 s for the long executor. The pilot and projected long executor together already exceed six hours before build and overhead. Local-only staging verified the binary, resource profile, scientific verdict and indexed replay prefix, then rejected the timing requirement before creating a long-case packet. The current driver has no validated exact restart. A future attempt under this plan requires a faster, equivalent cold replay whose measured pilot time is at most 1,083.636 s. [Machine-readable launch decision](evidence/20261211/six-hour/decision.json)

| REANA workflow | UUID | Result |
| --- | --- | --- |
| `gas-blob-evrard-six-hour-20261211-six-hour-build.1` | `f9da4491-6afd-4905-891c-5043504a5362` | Format, release build, Clippy and initial-state preflight passed at `a34ac772`. |
| `gas-blob-evrard-six-hour-20261211-pilot-indexed-six-hour.1` | `41a1d64f-acb0-4b7e-b37a-3d393e5c09a7` | Completed at t=0.2 using the frozen 16-thread team and 8 GiB. |

## Reproduce the evidence

These commands record the approved build and pilot submissions. The evidence reductions below also work from the archived pilot directory by replacing `out` with `"$packet/evidence/20261211/six-hour/pilot"`. [Build receipt](evidence/20261211/six-hour/build/build.json) · [Pilot packet](evidence/20261211/six-hour/pilot/case.json) · [Pilot workflow specification](evidence/20261211/six-hour/pilot/reana.yaml)

```sh
packet=benchmarks/gravity/gas-blob-evrard
dir=/tmp/openmhd-evrard-six-hour-20261211
stem=gas-blob-evrard-six-hour-20261211
python3 "$packet/reana.py" "$dir" "$stem" six-hour-build
python3 "$packet/reana.py" "$dir" "$stem" pilot-indexed-six-hour --resources "$packet/team16.json"

out="$dir/pilot-indexed-six-hour/outputs"
media="$dir/media"
python3 "$packet/check.py" "$out/stdout.txt" > "$dir/pilot-verdict.json"
python3 "$packet/timing.py" "$out" > "$dir/pilot-timing.json"
uv run --offline --no-project --python 3.9 --with scipy==1.13.1 \
  python "$packet/neighbors.py" "$out/stdout.txt" > "$dir/pilot-neighbors.json"
python3 "$packet/render.py" "$out/stdout.txt" "$dir/pilot-verdict.json" "$media"
ffmpeg -nostdin -xerror -v error -i "$media/evrard-pilot-indexed-six-hour.mp4" -map 0:v:0 -f null -
```
