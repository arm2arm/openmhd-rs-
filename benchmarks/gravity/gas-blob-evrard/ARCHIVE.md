# Historical unstructured gas pilot

The original serial and two threaded pilots have failed verdicts. The
[indexed pilot](SIX_HOUR_RESULT.md) reached `t = 0.2` and passed its
registered checks. The [six-hour decision](evidence/20261211/six-hour/decision.json)
withheld the full `t = 3` run on runtime grounds. The project owner disputed
the recovered visualization. Treat the rendering and full-collapse physics
as unvalidated. This archive contains no movie.

The proposed [seven-hour budget](seven-hour.json) and its runner changes
are preserved for review. Its original hashes match the private six-hour plan,
decision, pilot run and local build record. This is a proposed extension.
No new workflow was submitted for this archive.

## Recover the historical solver

First follow the [cloud archive instructions](../gas-blob-moving-100/ARCHIVE.md)
to restore the common solver and runner from #116. From this repository's
root, apply the additional patch to that same isolated checkout.

```sh
packet=benchmarks/gravity/gas-blob-evrard
git -C ../cloud-replay apply --check "$PWD/$packet/historical-crates.patch"
git -C ../cloud-replay apply "$PWD/$packet/historical-crates.patch"
cp -R "$packet" "../cloud-replay/$packet"
```

Together the two patches reproduced all seven changed Rust files byte for
byte from the original local snapshot `b889ecf5`. The additional patch
SHA-256 is `836cab38f9542790223ae8f1c3e5b2cedccb3955b92faa34693f889d99f48b22`.
The public versions of the decision, build record and service logs are
redacted. The proposed budget retains its original hash checks. Staging
requires the private decision and build records that match those hashes.
See the [public checksum notes](../../../docs/archive/2026-12-13/README.md).
