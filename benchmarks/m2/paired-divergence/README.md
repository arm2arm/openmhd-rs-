# Paired divergence results

[PROTOCOL.md](PROTOCOL.md) fixes the quantities and limits. The raw rows are in
`rows/`. Apply the limits with
`python verdict.py rows/localized.txt rows/static-wave.txt`, and add
`--fine` as the first argument for the 32³–128³ amendment.

## Localized fields, seed 1 mesh

| Field | Meshes | Field L1 error | Field order | Paired orders | Verdict |
|---|---|---|---|---|---|
| `xy` | 16³, 32³, 64³ | 27.97, 8.78, 2.16% | 1.803 | 1.70, 1.70, 1.78 | **failed** |
| `xyz` | 16³, 32³, 64³ | 30.95, 9.87, 2.44% | 1.785 | 1.62, 1.62, 1.73 | **failed** |
| `xy` | 32³, 64³, 128³ | 8.78, 2.16, 0.34% | 2.342 | 2.27, 2.28, 2.20 | passed |
| `xyz` | 32³, 64³, 128³ | 9.87, 2.44, 0.39% | 2.313 | 2.15, 2.17, 2.09 | passed |

Paired orders are for `cell_ls`, `face_mean` and `face_limited`. The second
verdict was registered after the first had failed and before any 128³ run. It
does not replace the first.

The local field order still rises with resolution: about 1.7, 2.0 and 2.7 from
16³ to 128³. These meshes therefore do not establish an asymptotic order.

The older strict rule asks the raw RMS to fall at each refinement. On
32³–128³ it still fails for `face_mean` on `xyz`: 0.2047, 0.2209, 0.2103.

The 128³ reference program reproduced the certified 64³ averages to 9.3e-16
(`xy`) and 1.9e-16 (`xyz`), against a limit of 1e-12.

## Static wave

All four wave and mesh combinations pass on 16³–64³.

## Evolved waves

The [C4 report](../deforming-ladder/c4/DIVERGENCE.md) covers all twelve families
from one executable. The table here and the transcript below describe the earlier
C3 states in `rows/evolved.txt`. The two stages use the same paired rule.

| Families | Meshes | Verdict |
|---|---|---|
| regular cells, fixed and rigid (4) | 16³, 32³, 64³ | passed |
| displaced cells, fixed and rigid (4) | 16³, 32³, 64³ | passed |
| deforming cells (4) | 16³, 32³ | no verdict, all checks passed so far |

The normalized paired error at 64³ is 0.008–0.019% on regular and 0.16–0.28% on displaced
cells, against a limit of 2%. Its order on displaced cells is 2.4 to 3.3. The older strict rule
fails for at least one operator in six of these eight families.

At 32³ the largest single-cell value on displaced cells reaches 1.2e-2. At 64³, where the
limit of 1e-2 applies, it is 6.7e-3.

## Complete verdicts

### Registered rule

<!-- replay: python3 verdict.py rows/localized.txt rows/static-wave.txt -->

```text
localized-xy-jitter: field L1 27.970% 8.782% 2.163%, order 1.803
  cell_ls      raw 0.3993 0.4985 0.4168 | exact 1.0681 0.8868 0.5874 | pair 0.8561 0.6133 0.3234 | order 1.70 | relative 3.962% | max 2.6e-01 | injected 39.02% | strict fail
  face_mean    raw 0.5144 0.7209 0.7189 | exact 1.2021 1.0913 0.8525 | pair 0.9193 0.6656 0.3491 | order 1.70 | relative 4.277% | max 4.0e-01 | injected 39.06% | strict fail
  face_limited raw 0.6018 0.5867 0.4741 | exact 1.4182 0.9331 0.5453 | pair 1.2992 0.8148 0.4405 | order 1.78 | relative 5.396% | max 2.3e-01 | injected 39.29% | strict pass
VERDICT localized-xy-jitter meshes=[16, 32, 64] FAIL cell_ls order, face_mean order, face_limited order

localized-xyz-jitter: field L1 30.953% 9.865% 2.440%, order 1.785
  cell_ls      raw 0.1064 0.1340 0.1196 | exact 0.2473 0.2254 0.1555 | pair 0.1979 0.1555 0.0842 | order 1.62 | relative 1.032% | max 7.5e-02 | injected 38.83% | strict fail
  face_mean    raw 0.1448 0.2047 0.2209 | exact 0.2912 0.2914 0.2492 | pair 0.2181 0.1713 0.0926 | order 1.62 | relative 1.135% | max 1.4e-01 | injected 38.84% | strict fail
  face_limited raw 0.1569 0.1746 0.1448 | exact 0.3588 0.2460 0.1562 | pair 0.3208 0.2192 0.1176 | order 1.73 | relative 1.440% | max 1.1e-01 | injected 38.94% | strict fail
VERDICT localized-xyz-jitter meshes=[16, 32, 64] FAIL field order, cell_ls order, face_mean order, face_limited order

static-standing-jitter: field L1 9.305% 0.945% 0.151%, order 2.973
  cell_ls      raw 0.0720 0.0403 0.0198 | exact 0.0845 0.0369 0.0173 | pair 0.0277 0.0119 0.0062 | order 2.08 | relative 0.262% | max 1.7e-03 | injected 4.72% | strict pass
  face_mean    raw 0.1057 0.0911 0.0823 | exact 0.1182 0.0883 0.0811 | pair 0.0294 0.0127 0.0066 | order 2.08 | relative 0.281% | max 6.2e-03 | injected 4.73% | strict pass
  face_limited raw 0.1711 0.1112 0.0448 | exact 0.1921 0.1152 0.0451 | pair 0.0510 0.0229 0.0111 | order 2.10 | relative 0.471% | max 2.6e-03 | injected 4.77% | strict pass
VERDICT static-standing-jitter meshes=[16, 32, 64] pass

static-standing-regular: field L1 8.139% 0.667% 0.045%, order 3.755
  cell_ls      raw 0.0680 0.0259 0.0072 | exact 0.0990 0.0284 0.0073 | pair 0.0310 0.0025 0.0002 | order 4.78 | relative 0.007% | max 1.6e-04 | injected 4.72% | strict pass
  face_mean    raw 0.0680 0.0259 0.0072 | exact 0.0990 0.0284 0.0073 | pair 0.0310 0.0025 0.0002 | order 4.78 | relative 0.007% | max 1.6e-04 | injected 4.72% | strict pass
  face_limited raw 0.1297 0.0836 0.0224 | exact 0.1360 0.0838 0.0224 | pair 0.0290 0.0024 0.0002 | order 4.74 | relative 0.007% | max 9.0e-04 | injected 4.73% | strict pass
VERDICT static-standing-regular meshes=[16, 32, 64] pass

static-travelling-jitter: field L1 9.305% 0.945% 0.151%, order 2.973
  cell_ls      raw 0.0720 0.0403 0.0198 | exact 0.0845 0.0369 0.0173 | pair 0.0277 0.0119 0.0062 | order 2.08 | relative 0.262% | max 1.7e-03 | injected 4.72% | strict pass
  face_mean    raw 0.1057 0.0911 0.0823 | exact 0.1182 0.0883 0.0811 | pair 0.0294 0.0127 0.0066 | order 2.08 | relative 0.281% | max 6.2e-03 | injected 4.73% | strict pass
  face_limited raw 0.1711 0.1112 0.0448 | exact 0.1921 0.1152 0.0451 | pair 0.0510 0.0229 0.0111 | order 2.10 | relative 0.471% | max 2.6e-03 | injected 4.77% | strict pass
VERDICT static-travelling-jitter meshes=[16, 32, 64] pass

static-travelling-regular: field L1 8.139% 0.667% 0.045%, order 3.755
  cell_ls      raw 0.0680 0.0259 0.0072 | exact 0.0990 0.0284 0.0073 | pair 0.0310 0.0025 0.0002 | order 4.78 | relative 0.007% | max 1.6e-04 | injected 4.72% | strict pass
  face_mean    raw 0.0680 0.0259 0.0072 | exact 0.0990 0.0284 0.0073 | pair 0.0310 0.0025 0.0002 | order 4.78 | relative 0.007% | max 1.6e-04 | injected 4.72% | strict pass
  face_limited raw 0.1297 0.0836 0.0224 | exact 0.1360 0.0838 0.0224 | pair 0.0290 0.0024 0.0002 | order 4.74 | relative 0.007% | max 9.0e-04 | injected 4.73% | strict pass
VERDICT static-travelling-regular meshes=[16, 32, 64] pass
```

### Amendment, 32³ to 128³

<!-- replay: python3 verdict.py --fine rows/localized.txt -->

```text
localized-xy-jitter: field L1 8.782% 2.163% 0.336%, order 2.342
  cell_ls      raw 0.4985 0.4168 0.2773 | exact 0.8868 0.5874 0.2913 | pair 0.6133 0.3234 0.1059 | order 2.27 | relative 1.298% | max 1.5e-01 | injected 38.88% | strict pass
  face_mean    raw 0.7209 0.7189 0.6662 | exact 1.0913 0.8525 0.6717 | pair 0.6656 0.3491 0.1132 | order 2.28 | relative 1.386% | max 2.5e-01 | injected 38.90% | strict pass
  face_limited raw 0.5867 0.4741 0.2789 | exact 0.9331 0.5453 0.2221 | pair 0.8148 0.4405 0.1535 | order 2.20 | relative 1.880% | max 1.3e-01 | injected 38.93% | strict pass
VERDICT localized-xy-jitter meshes=[32, 64, 128] pass

localized-xyz-jitter: field L1 9.865% 2.440% 0.392%, order 2.313
  cell_ls      raw 0.1340 0.1196 0.0806 | exact 0.2254 0.1555 0.0803 | pair 0.1555 0.0842 0.0315 | order 2.15 | relative 0.385% | max 4.0e-02 | injected 38.86% | strict pass
  face_mean    raw 0.2047 0.2209 0.2103 | exact 0.2914 0.2492 0.2100 | pair 0.1713 0.0926 0.0339 | order 2.17 | relative 0.415% | max 1.1e-01 | injected 38.87% | strict fail
  face_limited raw 0.1746 0.1448 0.0857 | exact 0.2460 0.1562 0.0678 | pair 0.2192 0.1176 0.0484 | order 2.09 | relative 0.593% | max 3.9e-02 | injected 38.89% | strict pass
VERDICT localized-xyz-jitter meshes=[32, 64, 128] pass
```

### Evolved waves

<!-- replay: python3 verdict.py rows/evolved.txt -->

```text
evolved-standing-jitter-fixed: field L1 12.619% 1.796% 0.239%, order 2.862
  cell_ls      raw 0.0659 0.0373 0.0181 | exact 0.0845 0.0369 0.0173 | pair 0.0295 0.0089 0.0038 | order 2.48 | relative 0.161% | max 1.3e-03 | injected 4.72% | strict pass
  face_mean    raw 0.0970 0.0869 0.0809 | exact 0.1182 0.0883 0.0811 | pair 0.0328 0.0096 0.0040 | order 2.52 | relative 0.170% | max 6.2e-03 | injected 4.72% | strict pass
  face_limited raw 0.1680 0.1119 0.0449 | exact 0.1921 0.1152 0.0451 | pair 0.0460 0.0159 0.0062 | order 2.44 | relative 0.265% | max 2.6e-03 | injected 4.75% | strict pass
VERDICT evolved-standing-jitter-fixed meshes=[16, 32, 64] pass

evolved-standing-jitter-rigid: field L1 47.511% 9.077% 1.212%, order 2.646
  cell_ls      raw 0.0382 0.0344 0.0177 | exact 0.0856 0.0370 0.0173 | pair 0.0521 0.0098 0.0038 | order 2.88 | relative 0.163% | max 1.3e-03 | injected 4.72% | strict pass
  face_mean    raw 0.0553 0.0802 0.0802 | exact 0.1194 0.0881 0.0812 | pair 0.0681 0.0128 0.0041 | order 3.02 | relative 0.176% | max 6.7e-03 | injected 4.72% | strict fail
  face_limited raw 0.0900 0.1045 0.0450 | exact 0.1929 0.1160 0.0454 | pair 0.1125 0.0200 0.0062 | order 3.09 | relative 0.265% | max 2.6e-03 | injected 4.75% | strict fail
VERDICT evolved-standing-jitter-rigid meshes=[16, 32, 64] pass

evolved-standing-jitter-sampled: field L1 13.872% 1.999%, order 2.795
  cell_ls      raw 0.0639 0.0372 | exact 0.0827 0.0369 | pair 0.0287 0.0085 | order 2.76 | relative 0.361% | max 4.7e-03 | injected 4.71% | strict pass
  face_mean    raw 0.0949 0.0868 | exact 0.1170 0.0883 | pair 0.0323 0.0092 | order 2.82 | relative 0.390% | max 1.2e-02 | injected 4.71% | strict pass
  face_limited raw 0.1642 0.1125 | exact 0.1915 0.1161 | pair 0.0466 0.0153 | order 2.61 | relative 0.651% | max 9.6e-03 | injected 4.82% | strict pass
INTERIM evolved-standing-jitter-sampled meshes=[16, 32] pass

evolved-standing-regular-fixed: field L1 9.934% 1.346% 0.170%, order 2.934
  cell_ls      raw 0.0646 0.0256 0.0072 | exact 0.0990 0.0284 0.0073 | pair 0.0348 0.0028 0.0002 | order 4.81 | relative 0.008% | max 1.6e-04 | injected 4.72% | strict pass
  face_mean    raw 0.0646 0.0256 0.0072 | exact 0.0990 0.0284 0.0073 | pair 0.0348 0.0028 0.0002 | order 4.81 | relative 0.008% | max 1.6e-04 | injected 4.72% | strict pass
  face_limited raw 0.1302 0.0822 0.0224 | exact 0.1360 0.0838 0.0224 | pair 0.0321 0.0034 0.0003 | order 4.42 | relative 0.012% | max 9.0e-04 | injected 4.73% | strict pass
VERDICT evolved-standing-regular-fixed meshes=[16, 32, 64] pass

evolved-standing-regular-rigid: field L1 35.302% 5.815% 0.754%, order 2.775
  cell_ls      raw 0.0454 0.0244 0.0071 | exact 0.0990 0.0284 0.0073 | pair 0.0537 0.0039 0.0002 | order 4.97 | relative 0.009% | max 1.6e-04 | injected 4.72% | strict pass
  face_mean    raw 0.0454 0.0244 0.0071 | exact 0.0990 0.0284 0.0073 | pair 0.0537 0.0039 0.0002 | order 4.97 | relative 0.009% | max 1.6e-04 | injected 4.72% | strict pass
  face_limited raw 0.0793 0.0810 0.0231 | exact 0.1316 0.0857 0.0232 | pair 0.0635 0.0055 0.0003 | order 4.92 | relative 0.012% | max 9.7e-04 | injected 4.73% | strict fail
VERDICT evolved-standing-regular-rigid meshes=[16, 32, 64] pass

evolved-standing-regular-sampled: field L1 11.724% 1.614%, order 2.861
  cell_ls      raw 0.0523 0.0210 | exact 0.0815 0.0234 | pair 0.0298 0.0024 | order 4.63 | relative 0.103% | max 1.4e-03 | injected 4.70% | strict pass
  face_mean    raw 0.0556 0.0222 | exact 0.0857 0.0246 | pair 0.0306 0.0024 | order 4.65 | relative 0.104% | max 1.3e-03 | injected 4.70% | strict pass
  face_limited raw 0.1661 0.1089 | exact 0.1816 0.1106 | pair 0.0304 0.0031 | order 4.28 | relative 0.133% | max 9.2e-03 | injected 4.76% | strict pass
INTERIM evolved-standing-regular-sampled meshes=[16, 32] pass

evolved-travelling-jitter-fixed: field L1 51.975% 10.108% 1.349%, order 2.634
  cell_ls      raw 0.0350 0.0344 0.0177 | exact 0.0845 0.0369 0.0173 | pair 0.0528 0.0094 0.0036 | order 2.93 | relative 0.155% | max 1.4e-03 | injected 4.72% | strict pass
  face_mean    raw 0.0513 0.0809 0.0805 | exact 0.1182 0.0883 0.0811 | pair 0.0702 0.0121 0.0038 | order 3.09 | relative 0.164% | max 6.1e-03 | injected 4.72% | strict fail
  face_limited raw 0.0831 0.1026 0.0446 | exact 0.1921 0.1152 0.0451 | pair 0.1269 0.0206 0.0061 | order 3.19 | relative 0.258% | max 2.7e-03 | injected 4.75% | strict fail
VERDICT evolved-travelling-jitter-fixed meshes=[16, 32, 64] pass

evolved-travelling-jitter-rigid: field L1 64.041% 14.311% 1.958%, order 2.516
  cell_ls      raw 0.0248 0.0326 0.0175 | exact 0.0856 0.0370 0.0173 | pair 0.0641 0.0109 0.0040 | order 3.00 | relative 0.169% | max 1.3e-03 | injected 4.72% | strict fail
  face_mean    raw 0.0362 0.0759 0.0796 | exact 0.1194 0.0881 0.0812 | pair 0.0864 0.0161 0.0044 | order 3.14 | relative 0.189% | max 6.6e-03 | injected 4.72% | strict fail
  face_limited raw 0.0576 0.0987 0.0447 | exact 0.1929 0.1160 0.0454 | pair 0.1532 0.0246 0.0065 | order 3.27 | relative 0.278% | max 2.6e-03 | injected 4.75% | strict fail
VERDICT evolved-travelling-jitter-rigid meshes=[16, 32, 64] pass

evolved-travelling-jitter-sampled: field L1 52.128% 10.154%, order 2.360
  cell_ls      raw 0.0341 0.0345 | exact 0.0827 0.0369 | pair 0.0519 0.0092 | order 3.49 | relative 0.393% | max 4.4e-03 | injected 4.71% | strict fail
  face_mean    raw 0.0507 0.0809 | exact 0.1170 0.0883 | pair 0.0697 0.0120 | order 3.54 | relative 0.511% | max 1.1e-02 | injected 4.72% | strict fail
  face_limited raw 0.0814 0.1029 | exact 0.1915 0.1161 | pair 0.1281 0.0209 | order 3.61 | relative 0.891% | max 9.1e-03 | injected 4.86% | strict fail
INTERIM evolved-travelling-jitter-sampled meshes=[16, 32] pass

evolved-travelling-regular-fixed: field L1 43.244% 7.615% 0.998%, order 2.719
  cell_ls      raw 0.0396 0.0240 0.0071 | exact 0.0990 0.0284 0.0073 | pair 0.0596 0.0043 0.0002 | order 5.00 | relative 0.010% | max 1.6e-04 | injected 4.72% | strict pass
  face_mean    raw 0.0396 0.0240 0.0071 | exact 0.0990 0.0284 0.0073 | pair 0.0596 0.0043 0.0002 | order 5.00 | relative 0.010% | max 1.6e-04 | injected 4.72% | strict pass
  face_limited raw 0.0764 0.0775 0.0222 | exact 0.1360 0.0838 0.0224 | pair 0.0667 0.0069 0.0003 | order 4.90 | relative 0.013% | max 8.9e-04 | injected 4.73% | strict fail
VERDICT evolved-travelling-regular-fixed meshes=[16, 32, 64] pass

evolved-travelling-regular-rigid: field L1 54.659% 10.747% 1.433%, order 2.627
  cell_ls      raw 0.0317 0.0233 0.0071 | exact 0.0990 0.0284 0.0073 | pair 0.0677 0.0051 0.0003 | order 5.00 | relative 0.011% | max 1.6e-04 | injected 4.72% | strict pass
  face_mean    raw 0.0317 0.0233 0.0071 | exact 0.0990 0.0284 0.0073 | pair 0.0677 0.0051 0.0003 | order 5.00 | relative 0.011% | max 1.6e-04 | injected 4.72% | strict pass
  face_limited raw 0.0560 0.0775 0.0229 | exact 0.1316 0.0857 0.0232 | pair 0.0925 0.0092 0.0004 | order 4.85 | relative 0.019% | max 9.7e-04 | injected 4.73% | strict fail
VERDICT evolved-travelling-regular-rigid meshes=[16, 32, 64] pass

evolved-travelling-regular-sampled: field L1 46.168% 8.350%, order 2.467
  cell_ls      raw 0.0306 0.0196 | exact 0.0815 0.0234 | pair 0.0512 0.0038 | order 4.75 | relative 0.162% | max 1.3e-03 | injected 4.70% | strict pass
  face_mean    raw 0.0327 0.0207 | exact 0.0857 0.0246 | pair 0.0534 0.0039 | order 4.77 | relative 0.167% | max 1.2e-03 | injected 4.70% | strict pass
  face_limited raw 0.0905 0.1011 | exact 0.1816 0.1106 | pair 0.1015 0.0100 | order 4.34 | relative 0.427% | max 8.5e-03 | injected 4.77% | strict fail
INTERIM evolved-travelling-regular-sampled meshes=[16, 32] pass
```
