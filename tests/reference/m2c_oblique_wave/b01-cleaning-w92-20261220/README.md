# Independent cleaning replay through W92

[Measurements](verification.json) · [Earlier histories](../b01-cleaning-w88-20261216/README.md) · [Procedure](../../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)

W89–92 added 6,162 intervals on the standing and travelling 8³ Alfvén
waves in three frames. The sets of face keys at the two ends of each
interval differed in 4,138 cases. The calculation uses binary64 ideal
MHD in a periodic unit cube with γ = 5/3.

W37–92 covers 86,282 intervals from six sealed W36 endpoints.
The endpoint face sets differed on 57,666 intervals. The ordered and
SVD fits each passed 88,352,768 cell-stage checks, both with peak
absolute error 8.47033e−22 against the 2e−13 limit. This tests the
nonconstant cleaning scalar. W1 sensitivity, intermediate topology,
full-period coverage and physical convergence remain open.

On nnewl2 job 6695 checked the inputs. Odd-numbered jobs 6715–6761
used four cores each to record the 24 runs. Job 6764 checked both
joined histories. The [auxiliary frame](../b01-origins-w92-20261220/README.md)
uses the same W88 parents. Replay both archives from the repository root.

```sh
python3 -B benchmarks/m2/alfven/cleaning/check_continuations.py tests/reference/m2c_oblique_wave 92 --parallel
```
