# Storage dominates the first two inverse orbital frequencies

The three [stress controls](PROTOCOL.md) and two short hydrodynamic
pilots passed their measurement checks on REANA. Neither pilot reached
a stationary state. Over the whole interval the pressure-weighted α
was 0.00220 for γ = 5/3 and 0.00227 for γ = 2. The corresponding
equilibrium predictions are 0.0200 and 0.0111. The energy drawn from
storage accounts for about 89% and 79% of cooling, respectively.

The end time is only a tenth of a cooling time. The stress grew between
the two halves of each pilot and mean Q declined. The saturated-stress
and fragmentation comparisons stay open. See the [five receipts](rows/provenance.json)
for source, binary and execution details. Recompute the table, including
the prerequisites, with `python3 -B check.py all rows` in this directory.

| Case | Window | Q | Mean α | Weighted α | α_eq | Shear power | Cooling | Storage | Residual |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| g53 | 0–1 | 1.57259 | 0.000970477 | 0.000967645 | 0.02 | 0.0021281 | 0.043985 | -0.0418627 | -5.79064e-06 |
| g53 | 1–2 | 1.53545 | 0.0035138 | 0.00349345 | 0.02 | 0.00734689 | 0.0420608 | -0.0346523 | 6.16065e-05 |
| g53 | 0–2 | 1.55402 | 0.00224214 | 0.00220231 | 0.02 | 0.00473749 | 0.0430229 | -0.0382575 | 2.7908e-05 |
| g2 | 0–1 | 1.57339 | 0.000957384 | 0.000954917 | 0.0111111 | 0.00210365 | 0.0244774 | -0.0223796 | -5.8535e-06 |
| g2 | 1–2 | 1.53819 | 0.00366325 | 0.00364313 | 0.0111111 | 0.00770974 | 0.0235136 | -0.0157452 | 5.86589e-05 |
| g2 | 0–2 | 1.55579 | 0.00231032 | 0.00227204 | 0.0111111 | 0.00490669 | 0.0239955 | -0.0190624 | 2.64027e-05 |
