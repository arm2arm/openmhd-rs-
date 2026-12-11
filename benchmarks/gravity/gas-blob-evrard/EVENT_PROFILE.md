# Frozen first-event replay

This bounded comparison stops at the third archived output, t=0.075. It starts from the original frozen sites and uses the same timestep rule, gravity kicks, affine path, dyadic level, compulsory witnesses and physical guards as the 16-thread pilot. The one event window under test begins at t=0.05 and advances 258 microsteps. Profile work does not qualify the t=0.2 pilot or authorize t=3. [Replay limits and immutable prefix digest](event-profile.json)

Run two separate REANA cases concurrently on a common pinned executable. Each uses 16 explicit Rayon threads, 8 GiB and a 600 s deadline. The baseline uses the existing all-pairs endpoint clipping. The candidate uses the existing exact occupied-bin periodic clipper only for the endpoint tessellation in a certified zero-field gas branch. Both construct the endpoint operators, solve the two Heun stages, apply the geometric conservation correction and audit the physical ledger on the same knots. The profile measures endpoint materialization and tessellation, operator construction, and Heun plus ledger separately. Planning, state rebinds, and gravity kicks remain included in the macro wall metric.

Require bitwise matching archived state, topology and budget records for the baseline, and matching baseline and candidate records. Require equal witness, guard-knot and per-step fingerprints over the trial geometry, predictor/accepted conserved states, physical face rates and GCL corrections. Require at least 20% lower first-event macro wall time. A mismatch or insufficient improvement retains the baseline and leaves all original limits in place.

## Measured result

The two REANA replays passed all eight gates. The baseline reproduced the retained trajectory up to t=0.075 byte for byte in the archived cell, budget and topology records. The indexed clipper reproduced those same records, the same plan fingerprint with 749 witnesses and 259 knots, and all 258 per-microstep fingerprints. [Replay verdict](evidence/20261211/event-profile-verdict.json)

| Measured work | All pairs | Indexed |
| --- | ---: | ---: |
| Event planning | 45.011 s | 45.149 s |
| Endpoint tessellation over 258 microsteps | 301.543 s | 106.730 s |
| Endpoint operator construction | 10.333 s | 11.292 s |
| Physical Heun update and ledger | 5.752 s | 5.986 s |
| Whole event macro | 369.485 s | 175.067 s |
| Whole replay to t=0.075 | 442.017 s | 248.403 s |

Tessellation accounts for 81.6% of the baseline event macro wall time. Using the existing exact bin exclusion reduces that phase by 64.6% and the whole event macro by 52.6%. The opt-in indexed branch is qualified on this recorded trajectory. Normal solver and pilot entry points still use the original endpoint selection. The indexed prefix alone exceeds the 180 s maximum allowed for a complete t=0.2 pilot by the frozen t=3 runtime projection. The t=3 workflow has no submission.

| Workflow | Identifier |
| --- | --- |
| [Common build](evidence/20261211/profile-build/build.json) | `ee5d9b76-9aec-4c8f-bf57-5f80290da8f5` |
| [All-pairs replay](evidence/20261211/profile-baseline/run.json) | `da6a9788-6d7b-4b35-af65-355df531bc29` |
| [Indexed replay](evidence/20261211/profile-indexed/run.json) | `2ff17056-9338-44e6-a5c4-a0b20adc37e8` |

The measured executable was built from `ed9ba824`. Reproduce the build and submit the two cases concurrently after preflight:

```sh
packet=benchmarks/gravity/gas-blob-evrard
dir=/tmp/openmhd-evrard-profile-20261211
stem=gas-blob-evrard-profile-20261211
python3 "$packet/reana.py" "$dir" "$stem" profile-build
python3 "$packet/reana.py" "$dir" "$stem" profile-baseline --resources "$packet/team16.json" &
python3 "$packet/reana.py" "$dir" "$stem" profile-indexed --resources "$packet/team16.json" &
wait
python3 "$packet/event_profile.py" "$dir/profile-baseline/outputs" "$dir/profile-indexed/outputs"
```
