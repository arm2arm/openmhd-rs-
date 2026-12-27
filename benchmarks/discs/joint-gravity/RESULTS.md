# Self-gravity of a mixture on the moving mesh

All six [controls](PROTOCOL.md) passed on REANA on 26 December 2026 UTC.
The comparison covers a common gas and dust deposit, a vacuum boundary
above and below the box and a sheared horizontal direction. Both
species see the same gravity. These tests cover the initial force and
a short kick. They leave the turbulent stratification comparison open.

## Measured errors

The force errors are normalized by the corresponding peak acceleration,
except for the zero horizontal reference on both Gaussian columns.
There the horizontal entries are absolute in code units. The last column
normalizes the net internal force by the sum of force magnitudes.

| Profile | N | Potential | x force | y force | z force | Net force |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| centred column | 16 | 0.0025285 | 1.9429e-15 | 1.8226e-15 | 0.0059778 | 4.7818e-17 |
| centred column | 32 | 0.00063027 | 1.73e-15 | 1.6428e-15 | 0.0015438 | 1.4531e-18 |
| displaced column | 16 | 0.0018197 | 2.0736e-15 | 2.6469e-15 | 0.0087605 | 8.0967e-15 |
| displaced column | 32 | 0.00045519 | 1.6553e-15 | 1.6698e-15 | 0.0023792 | 2.4179e-14 |
| horizontal product | 16 | 0.023353 | 0.033929 | 0.033929 | 0.043859 | 2.7624e-16 |
| horizontal product | 32 | 0.0060918 | 0.0089435 | 0.0089435 | 0.011448 | 7.7013e-16 |
| sheared product | 16 | 0.023044 | 0.035261 | 0.033484 | 0.043651 | 6.0012e-16 |
| sheared product | 32 | 0.0059887 | 0.0092521 | 0.0087912 | 0.011362 | 6.2425e-16 |

Peak kick errors were 6.2959e-07 for gas and 1.9325e-07 for dust.
Both local peers rejected all five malformed inputs.

## Replay

The [six receipts](rows/provenance.json) record the source and binary
hashes, one test process with two CPUs and 4 GiB per case, and the
specific command for each row. The release executable was built on
Linux with Rust 1.101.0, LTO disabled and 16 codegen units. Recompute
the table and the verdict from this directory with

```sh
python3 -B check.py rows
```

## Local construction and collective rejection

The [seven regression workflows](regression/provenance.json) at
`1995f492e7` passed. A rank can again construct an undivided local
box without self-gravity without calling other peers. A mock peer
rejects any communication in that control. The shared gravity path
still rejects all five invalid deposits on both peers. Running
`python3 -B check.py regression` here reproduces the six original
measurements on the revised implementation.
