# Reproduce the cold carbon controls

The [limits](PROTOCOL.md) were committed at `5d78a3c9e` before the
experiments. The code at `86c1cfd4927ba6ed38fffc5d011016779d811a07`
supplies the Linux release binary. The [reduction](measure.py) at
`e8d0ca6be` runs each RK4 calculation in a separate workflow. Use this
version together with [the common reader](../reduce.py). All scientific
calculations, builds, formatting, checks and tests run on REANA.

## Check archived evidence

Stage both Python files as `measure.py` and `reduce.py`, together with
[runs.json](evidence/runs.json) and
[references.json](evidence/references.json). In a one-CPU, 2 GiB
workflow using the pinned [reduction image](evidence/reduction.json),
execute the following.

```sh
python3 -B measure.py runs.json references.json > results.json
```

Compare the bytes with [results.json](results.json) and its worker
digest. The reader checks the named commands, executable, individual
outputs, order of prerequisite workflows and the original 22 limits.
It recomputes the 60 enriched states with 90-digit decimal arithmetic and reads
the four reference integrations separately. The [model](MODEL.md)
describes the populations, units and table identifiers.

## Rebuild and repeat

Use a clean checkout of the exact release source. The [staging
script](../stage.py) takes Python 3.11 or newer and the locked Cargo
registry archives. It stages uncompressed raw parts with SHA-256
digests. Local work is limited to staging, submission, monitoring and
reading small receipts. Use new workflow names for fresh repeats.

```sh
d=benchmarks/cosmology/cooling-tables
work=results/cold-carbon-rerun
python3 -B "$d/stage.py" "$work/compile"
cd "$work/compile"
reana-client run -w "$(cat intent)-repeat" -o CACHE=off
```

The [worker](../build.py) requests four CPUs and 16 GiB. Check the
source manifest digest
`0ea06ee2455bd71c5daedd65e4d65f8aac2868b883de21a35512995d6533a02f`,
the build receipt and all command statuses before using the binary.
The original release used Rust 1.101.0, LTO disabled, 16 codegen units
and the test executable with SHA-256
`4bd416cb6ba6f54173ef942bbbb3b90299b35a6e599bcdac4db2cfb04fb02d7d`.

Use [the existing single-test procedure](../REPLAY.md) with the
commands and test inventory in this study's [runs.json](evidence/runs.json).
Stage the verified binary as `unit.part000`, using the compressed or
raw bytes specified by the individual command. Use one CPU, one thread
and 2 GiB per test, with each command as `execute.sh`. Update
the expected binary and transport hashes on a fresh build. Run `bash execute.sh` in
separate workflows for the 19 cases whose last path component does
not begin with `zone_`. Verify the command and output digests and
exactly one passing test in each job before continuing.

Release the 14 `zone_` tests and four RK4 jobs concurrently, again
with one workflow per case. For each of the four Python references,
stage both Python files from the reduction version above. Use
[the exact reference scripts](evidence/references.json). Each runs
one of the following commands on a worker with one CPU and 2 GiB.

```sh
python3 -B measure.py rk4 cool 256
python3 -B measure.py rk4 cool 512
python3 -B measure.py rk4 heat 256
python3 -B measure.py rk4 heat 512
```

Preserve raw progress and receipt bytes. Compare the table identities,
field errors, histories and limits in a fresh REANA reduction. The
archived reader pins the workflow names and run numbers. Record the
fresh identifiers and adjust the reader's name checks for a repeat,
preserving the original evidence and numerical limits.

## Transport and recovery

The first 19 case submissions used the raw 1,445,528-byte binary. Eleven
uploads reported failure and left their workspaces in the created state.
The [compression job](evidence/pack.json) used a new REANA step on the
release workspace to run `gzip -n -9 -c unit.bin > unit.gz`. It verified
the input and emitted the SHA-256 digest
`aa3fecf2755dabb741388a59fab7d7f5d3262b550600c3d1fe4122a6cb2f16c7`
for the 561,725-byte file. It ran no test. To reproduce it, pass the
[compression specification](evidence/pack.yaml) to
`reana-client restart -w RELEASE.1 -f pack.yaml -o CACHE=off`
after checking the build, adjusting the binary digest for a new build.

Recovery checked status and sizes in the same case workspaces. Complete
raw files stayed in place. Incomplete files and the corresponding
launch scripts were replaced before starting those jobs. A compressed
command checks the compressed bytes, unpacks on the worker and checks
the same release digest as a raw command. All jobs use the same test
binary and each case has a single workflow run. No local compression
or decompression is needed.
