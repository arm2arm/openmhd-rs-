# Replaying the photometry reductions

Run from `benchmarks/galaxy/stellar-winds/photometry`. Use a fresh ignored
output directory. No simulation or legacy renderer needs to run. The two
[original model archives](../README.md#reproduction) belong together in
`FILTERS` under the names `bc03.tar.gz` and `UVIS.zip`. Use the original
[Draine table](../DUST.md#checks-and-reproduction) as `CURVE`. Set `RUNS` to
the directory containing `{kinetic,thermal}/[frames/]restart.bin` and the
corresponding `frame-0100.bin` beside each restart. Set `INTRINSIC` and
`DIRECT` to the two directories of original linear NPZ images.

The recorded local reduction used Python 3.12.13, NumPy 2.5.5, SciPy 1.18.1,
Matplotlib 3.11.2 and Pillow 13.0.0. Use a separate environment. All
numerical tests run on REANA. These local commands fetch references, read
archived data and plot measurements.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1 NUMEXPR_NUM_THREADS=1 MPLBACKEND=Agg
OUT="$(git rev-parse --show-toplevel)/results/photometry-replay"
mkdir -p "$OUT"
python3 -B inputs.py "$OUT/references"
python3 -B spiral.py "$RUNS" "$FILTERS/bc03.tar.gz" "$CURVE" "$OUT/references" "$OUT/spiral"
python3 -B maps.py "$INTRINSIC" "$DIRECT" "$OUT/maps"
```

[inputs.py](inputs.py) downloads the three SDSS DR6 responses, the NGC 3184
Table 3 measurements and the GALAXEV archive containing the Vega standard
and Buser curves. It only writes new files after verifying SHA-256. For
VizieR it canonicalizes the 32 selected rows to galaxy, integer arcsec and
g, σg, r, σr, i, σi with two decimals, comma separated with LF terminators.
This excludes changing server timestamps. The [measured comparison](spiral.json)
pins the camera, hashes, versions and model inputs. [maps.json](maps.json)
records the separate original projections. The [parent run record](../evidence.json)
gives the solver build and restart lineage.

## Independent tests on REANA

[prepare.py](prepare.py) writes private offline workspaces, including a
checksum-verified STScI wheel compatible with the project's pinned Linux
CPython 3.11 image. Only the audit job needs external science data. The
script reads the image reference from the project's REANA runner. It
creates one workflow for the coupled library audit and one for each
independent small unit case. Each requests one CPU and 2 GiB with
one BLAS thread. Use the authorized project client environment and a
fresh unique prefix. Never publish the staged workspaces.

```sh
curl -fLsS 'https://files.pythonhosted.org/packages/e5/45/bc4230a9c165a4603f04ab8f2971b04a1466d437a5c3df12e4aafddad212/synphot-1.3.0-cp311-cp311-manylinux_2_5_x86_64.manylinux1_x86_64.manylinux_2_17_x86_64.manylinux2014_x86_64.whl' -o "$OUT/synphot.whl"
python3 -B prepare.py "$FILTERS" "$CURVE" "$OUT/references" "$OUT/synphot.whl" "$OUT/work"
prefix="phot-$(date -u +%Y%m%d%H%M%S)"
printf '%s\n' "$prefix" > "$OUT/prefix"
for case in audit spectrum rotation aperture colours
do
  (cd "$OUT/work/$case" && reana-client run -w "$prefix-$case" -o CACHE=off) &
done
wait
```

Check every client result and status before downloading. Resolve uncertain
submissions by inspecting their original names. Do not retry blindly.
For a fresh prefix with run number 1, use the following after completion.

```sh
prefix=$(cat "$OUT/prefix")
for case in audit spectrum rotation aperture colours
do
  reana-client status -w "$prefix-$case.1" --json
  mkdir -p "$OUT/download/$case"
  reana-client download -w "$prefix-$case.1" -o "$OUT/download/$case" receipt progress report.tgz
done
tar -xzf "$OUT/download/audit/report.tgz" -C "$OUT/download/audit"
```

The audit step runs `python3 -B stellar-winds/photometry/audit.py inputs inputs/mw31.dat inputs/src.tgz output`.
The four other steps each run `python3 -B stellar-winds/photometry/checks.py Checks.test_NAME`
with their respective case name. [Execution evidence](execution.json) records
the actual workflows and measurements. The replay packager reproduces the
scientific commands with a fresh tar envelope. Its scripts and paths differ
from the private staging helper used for the recorded jobs. The audit
reports discrepancies without imposing a new qualification threshold.

All four [unit cases](checks.py) finished with exit 0. The analytic
flat and sloped spectra with a grey screen gave a maximum relative error
of 4.78 × 10⁻¹⁰. The rotated cube gave the expected four columns. The
aperture case checked constant and linear profiles, pixel sampling and
invalid inputs. The colour case recovered both prescribed slopes and
verified invariance to common flux scaling. The jobs reported a 2 GiB
memory limit. Their CPU quota was unlimited, so the one-CPU request does
not demonstrate a dedicated reservation.

Use [SHA256SUMS](SHA256SUMS) to verify this published reduction with
`shasum -a 256 -c SHA256SUMS`. Other package versions and CPUs can change
final digits and plot bytes.
