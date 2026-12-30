# Joining the shock observers and damping

Short interface checks for merge `a41e5d6fc`, combining the four
observer studies at `b49640b38` and the upstream damping and stability
watch at `82fb392c0`. Keep upstream production behavior intact.
No new resolution ladder or acceptance decision is planned.

Verify the four original receipt archives at their recorded revisions.
The original unmodified archive comparison must still report the six
historical differences in 18 quantities. Preserve the two failed sheet
profiles. Neither historical count applies to the damping variant.

Use one newly built release test executable for ten independent REANA
workflows, submitted together. Each requests 4 CPUs, 4 GiB, four Rayon
threads, one Rust test thread and one thread per numerical library.
Require exactly one named passing Rust test and verified executable,
script and output digests per workflow. Keep every original assertion.

* Exercise all four observer interfaces with the jump condition, matching
  observed evolution, byte-preserving restarted passive transport and
  stationary crossed curls. Require two complete passive replay pairs.
* Check the energy of the heated gas and the existing N = 96 heated and
  force-only shock comparison.
* Keep all four damping controls, including N = 96 shock, stationary
  gas, restart and the stop on excessive growth. Both the heated and
  damped shock use the upstream limit of 0.05 on absolute bias of each
  of the three volume averages. This is a single resolution.
