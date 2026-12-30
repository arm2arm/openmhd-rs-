# Replay the C3 host measurements

[Protocol](PROTOCOL.md) at `de94fa386` · [Observer](observe.py),
[decoder](records.py), [controls](test_observer.py) and [comparison](compare.py)
at `78b00f5d4` · [Common plot](plot.py) at `46dfa20bc`.

## Inputs

Use the repository at this revision and a configured REANA client.
These four public snapshots are sufficient. No solver, original
initial-condition file or private radiation table is needed. The
first two are preserved in an earlier REANA archive audit. The original
simulation workflow for the 32³ parent is unknown. Its provenance rests
on the [matching history, common phases and companion snapshot](../../../cooling-tables/coupled/parents/PROVENANCE.md).

| Local name | Existing workflow | File in that workflow |
| --- | --- | --- |
| `start-32.bin` | `om26-c2x24caf2695n54737ca3e-nearest.1` | `parent32.bin` |
| `start-64.bin` | `om26-c2x24caf2695n54737ca3e-nearest.1` | `parent64.bin` |
| `end-32.bin` | `om26-uv-22fc5bb8e8-low-direct.1` | `box/restart.bin` |
| `end-64.bin` | `om26-uv-e5f899e9ad-direct.1` | `box/restart.bin` |

Retrieve each file into a different directory before assigning these
local names. If a binary is no longer available, an exact copy from
another archive is sufficient. The [observer receipts](evidence/observers.json)
record its expected SHA-256 as `box.bin`. The two endpoints also have
archived gas, star and dark row hashes, enforced on the worker. A new
simulation with a similar name cannot substitute for one of these files.

## Staging and launch

Run the following staging commands from the repository root.
[prepare.py](prepare.py) copies the original source files and raw
1,600,000-byte pieces into a new directory for each workflow. It verifies
all input digests, the pinned image and the exact command digest before
writing the workflow specifications. This local step does no physics,
compilation, plotting or numerical reduction. The original job names
in the receipts are for retrieval. Use a fresh name prefix when replaying.

```sh
d=benchmarks/cosmology/formation-history/host/matched
mkdir -p results
work=$(mktemp -d "$PWD/results/host-audit.XXXXXX")
python3.11 -B "$d/prepare.py" checks "$work/checks"
```

Submit each directory in a ready phase independently and concurrently,
using a fresh prefix of your choice. Keep the requested CPU, memory
and 900 s command limits in the staged specifications. Disable caching.

```sh
submit_host_phase() {
    for case_path in "$work/$1"/*
    do
        (
            cd "$case_path" || exit 1
            job="$prefix-${case_path##*/}"
            printf '%s\n' "$job" > intent
            reana-client run -w "$job" -o CACHE=off
        ) &
    done
    wait
}
submit_host_phase checks
```

The submit commands only stage and request runs. Verify completion
before each next phase. If an upload is interrupted, check its existing
ID, uploaded pieces and state before resuming the same job. Each receipt
contains the concatenated SHA-256 records, resource report, exit status
and `progress` digest. Compare the output before submitting dependents.

1. The seven [controls](evidence/controls.json) must all record one
   passing test each. Timings in the Python unit output vary.
2. Place the four binaries in a directory named by `boxes`. Stage with
   `python3.11 -B "$d/prepare.py" snapshots "$work/snapshots" --boxes "$boxes"`
   and call `submit_host_phase snapshots`. The four outputs are the
   unmodified JSON records [start-32](evidence/start-32.json),
   [start-64](evidence/start-64.json), [end-32](evidence/end-32.json)
   and [end-64](evidence/end-64.json). Require exact `progress` digests
   against [the checksums](evidence/observers.json). The field includes
   every dark row within four comoving Mpc/h of the original 64³ anchor.
3. For an archive-only replay this step can use the four verified records
   in Git. Stage `python3.11 -B "$d/prepare.py" comparison "$work/comparison"`
   and call `submit_host_phase comparison`. Compare to [the result](evidence/comparison.json)
   with [its receipt](evidence/comparison-receipt.json). An exact replay
   of this calculation checks the correspondence and overlap. The raw
   archives are still required to rebuild the components themselves.
4. To render the projection, stage
   `python3.11 -B "$d/prepare.py" figure "$work/figure"` and call
   `submit_host_phase figure`. The [receipt](evidence/figure-receipt.json)
   records Matplotlib and the digest of [hosts.png](evidence/hosts.png).
   A changed rendering library may produce a different PNG.

All four phases operate on copies. Every snapshot worker reads the
same committed selection and transfer records. The four final inputs
of the comparison are identical to the downloaded observer outputs.
