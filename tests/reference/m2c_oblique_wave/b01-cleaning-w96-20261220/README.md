# Independent cleaning replay across the W94 restart

[Measurements](verification.json) · [Earlier histories](../b01-cleaning-w92-20261220/README.md) · [Procedure](../../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)

W93–96 added 6,156 intervals for the standing and travelling 8³ Alfvén
waves in three frames. The sets of face keys at the endpoints differed
in 3,402 cases. The native runs for W93 and W94 preceded the storage
interruption. The next two windows used the verified restart from W94.
Each trajectory used binary64 ideal MHD in a periodic unit cube with γ = 5/3.

W37–96 covers 92,438 intervals from six sealed W36 endpoints.
The endpoint face sets differed on 61,068 intervals. The ordered and
SVD fits each passed 94,656,512 cell-stage checks with peak absolute
error 8.47033e−22 against the 2e−13 limit. This tests the nonconstant
cleaning scalar. W1 sensitivity, intermediate topology, full-period
coverage and [physical accuracy](../b01-errors-w96-20261220/README.md)
remain separate questions.

On nnewl2 job 7014 checked the inputs at revision `9c6e0ad3`.
Even-numbered jobs 7016–7062 recorded 24 trajectories on four cores
each. Job 7064 reviewed the two fits across the joined histories.
The [position replay](../b01-origins-w96-20261220/README.md) uses the
same W92 parents. Check both archives from the repository root.

```sh
python3 -B benchmarks/m2/alfven/cleaning/check_continuations.py tests/reference/m2c_oblique_wave 96 --parallel
```
