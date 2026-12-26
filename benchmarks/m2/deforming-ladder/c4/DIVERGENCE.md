# Divergence of the twelve C4 waves at the end of one period

[Wave errors and decision](README.md) · [Registered limits](../../paired-divergence/PROTOCOL.md) · [Earlier C3 reports](../../paired-divergence/README.md#evolved-waves)

For each operator D, the paired RMS measures the pointwise difference
D(B) − D(B̄) on the same cells. Subtract the fields' divergences
before forming the volume-weighted norm. The three operators use a
cell least-squares fit, the arithmetic mean at each face and a limited face
reconstruction. The signed sum applies to arithmetic faces. The maximum
is the largest raw value of h|D(B)|/|B| in any cell on the finest grid.

In each block the meshes have 16³, 32³ and 64³ cells. The columns `raw`, `exact`
and `pair` are RMS values. Order is fitted after multiplying the difference
by the cell size. The relative value multiplies the paired RMS by the length
1/(2π√14) and divides by the perturbation amplitude 0.1.
The injected perturbation must be detected and exceed the 2% limit.
The last word of each row records the older test that the raw RMS must
fall on both refinements. A paired pass leaves a strict failure in place.
[Endpoint rows](evolved.txt) also include 8³, where there is no limit.

<!-- replay: python3 ../../paired-divergence/verdict.py evolved.txt -->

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

evolved-standing-jitter-sampled: field L1 13.872% 1.999% 0.262%, order 2.863
  cell_ls      raw 0.0639 0.0372 0.0181 | exact 0.0827 0.0369 0.0173 | pair 0.0287 0.0085 0.0036 | order 2.49 | relative 0.154% | max 1.3e-03 | injected 4.72% | strict pass
  face_mean    raw 0.0949 0.0868 0.0810 | exact 0.1170 0.0883 0.0813 | pair 0.0323 0.0092 0.0038 | order 2.54 | relative 0.161% | max 6.6e-03 | injected 4.72% | strict pass
  face_limited raw 0.1642 0.1125 0.0449 | exact 0.1915 0.1161 0.0452 | pair 0.0466 0.0153 0.0059 | order 2.49 | relative 0.253% | max 2.7e-03 | injected 4.75% | strict pass
VERDICT evolved-standing-jitter-sampled meshes=[16, 32, 64] pass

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

evolved-standing-regular-sampled: field L1 11.724% 1.614% 0.206%, order 2.915
  cell_ls      raw 0.0523 0.0210 0.0059 | exact 0.0815 0.0234 0.0061 | pair 0.0298 0.0024 0.0002 | order 4.79 | relative 0.007% | max 2.0e-04 | injected 4.72% | strict pass
  face_mean    raw 0.0556 0.0222 0.0062 | exact 0.0857 0.0246 0.0064 | pair 0.0306 0.0024 0.0002 | order 4.81 | relative 0.007% | max 1.9e-04 | injected 4.72% | strict pass
  face_limited raw 0.1661 0.1089 0.0387 | exact 0.1816 0.1106 0.0389 | pair 0.0304 0.0031 0.0003 | order 4.34 | relative 0.013% | max 2.2e-03 | injected 4.73% | strict pass
VERDICT evolved-standing-regular-sampled meshes=[16, 32, 64] pass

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

evolved-travelling-jitter-sampled: field L1 52.128% 10.154% 1.356%, order 2.632
  cell_ls      raw 0.0341 0.0345 0.0177 | exact 0.0827 0.0369 0.0173 | pair 0.0519 0.0092 0.0035 | order 2.94 | relative 0.150% | max 1.2e-03 | injected 4.72% | strict fail
  face_mean    raw 0.0507 0.0809 0.0806 | exact 0.1170 0.0883 0.0813 | pair 0.0697 0.0120 0.0037 | order 3.11 | relative 0.159% | max 6.5e-03 | injected 4.72% | strict fail
  face_limited raw 0.0814 0.1029 0.0445 | exact 0.1915 0.1161 0.0452 | pair 0.1281 0.0209 0.0059 | order 3.22 | relative 0.251% | max 2.8e-03 | injected 4.75% | strict fail
VERDICT evolved-travelling-jitter-sampled meshes=[16, 32, 64] pass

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

evolved-travelling-regular-sampled: field L1 46.168% 8.350% 1.098%, order 2.697
  cell_ls      raw 0.0306 0.0196 0.0059 | exact 0.0815 0.0234 0.0061 | pair 0.0512 0.0038 0.0002 | order 4.98 | relative 0.009% | max 2.0e-04 | injected 4.72% | strict pass
  face_mean    raw 0.0327 0.0207 0.0062 | exact 0.0857 0.0246 0.0064 | pair 0.0534 0.0039 0.0002 | order 5.00 | relative 0.009% | max 1.9e-04 | injected 4.72% | strict pass
  face_limited raw 0.0905 0.1011 0.0384 | exact 0.1816 0.1106 0.0389 | pair 0.1015 0.0100 0.0005 | order 4.81 | relative 0.022% | max 2.2e-03 | injected 4.73% | strict fail
VERDICT evolved-travelling-regular-sampled meshes=[16, 32, 64] pass
```
