# Full-width radial comparison

On 27 December 2026 at 10:56 UTC REANA accepted the [first twelve
histories](launch-6.json) through Ωt = 6. The two gases, two starting
caps and three square grids run independently. The [protocol](PROTOCOL.md)
keeps the original 8 × 8 domain. A submission provides no measurement
of radial convergence. The [strip exclusion](../strip/RESULTS.md)
remains in force.

All [25 Rust controls](rust-controls/provenance.json) passed on the
locked Linux release, including a step and native restart at each
finer size for both gases. The [first Python group](first-controls/provenance.json)
had seven passes and one rejected synthetic receipt. All [eight
corrected checks](controls/provenance.json) passed with the same reader.
The 128² balanced histories and radial profiles reproduced all
three original releases with Python 3.9 and 3.12.

The [roadmap replay](../../../../roadmap-20261227/replay_recent.py)
binds the submitted commands and resource requests to those controls,
the release binary, the protocol and the original square records.
After a complete group is archived, run `python3 -B square.py rows --through 6`.
The [reader](square.py) verifies both hashes of each capture, every
trial and accepted step, each stored field, the integrated power
accounts and all sampling limits. At 128² and cap 1/512 every
physical byte must match the earlier balanced output. The
[cross-build correction](CHECKPOINTS.md) records the literal verdict
and checks executable-bound hashes separately. All [11 revised
reader controls](checkpoint-controls/provenance.json) passed before
the first completed group. Prefix checks within one build include
the exact checkpoint bytes.
Differences use finer minus coarser for scalar measurements and
absolute values in 64 equal profile bins. A numerical failure returns
1. Invalid evidence returns 2. Either holds the next group.

## Two histories submitted again

On 29 December 2026 ten of the twelve histories had finished with status 0. The two at 256² with
cap 1/512 never started. REANA still listed them as pending two days after submission. They were
submitted again at 10:51 UTC with the same program, command, container and resources
under [new names](resubmission-6.json). This was recorded while both
replacements were in their first minute, before any of their output was read and before the reader opened
any of the other ten. The original launch record stays unchanged. The reader will accept
these two replacement names and no others. All other checks and limits stay as registered.
