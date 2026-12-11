# Rotating gas disks on a moving Voronoi mesh

These five 2D ideal-gas demonstrations use prescribed radial gravity and
reflecting box walls. Gas flows across moving Voronoi faces, so a cell can
change its mass as its generator moves. The calculations use first-order
finite-volume hydrodynamics and one predictive Lloyd pass per accepted step.
Magnetic fields and gas self-gravity are outside the scope of these runs.

| Movie | Cells | Runtime | Size | What to watch |
| --- | ---: | ---: | ---: | --- |
| [![Gas surface-density map and three generator tracks](../images/rotating_voronoi_disk/rotating-voronoi-disk.jpg)<br>Rotating Gaussian disk](../images/rotating_voronoi_disk/rotating-voronoi-disk.mp4) | 950 | 16 s | 10.7 MiB | Surface density, three generator tracks and a close-up of one moving polygon |
| [![Pressure map with the heater marked at the center](../images/rotating_voronoi_disk/heated-voronoi-disk.jpg)<br>Steadily heated Gaussian disk](../images/rotating_voronoi_disk/heated-voronoi-disk.mp4) | 950 | 16 s | 14.0 MiB | A stationary Gaussian heater raises the central pressure. Cell color shows surface density times temperature, numerically equal to pressure in the adopted units |
| [![Moving cells and the inset showing outward velocity ripples](../images/rotating_voronoi_disk/pulsing-voronoi-disk.jpg)<br>Faster Gaussian disk with heat pulses](../images/rotating_voronoi_disk/pulsing-voronoi-disk.mp4) | 1,250 | 30 s | 31.4 MiB | Ten central heat bursts launch outward ripples. The inset compares annular radial velocity against a matched heat-off run |
| [![Exponential disk with cell tracking and radial ripple insets](../images/rotating_voronoi_disk/exponential-voronoi-disk.jpg)<br>Pulsed exponential disk](../images/rotating_voronoi_disk/exponential-voronoi-disk.mp4) | 1,500 | 15 s | 25.8 MiB | A softened, tapered exponential surface-density profile and a nearly flat rotation curve across the main disk |
| [![The finer Voronoi mesh and radial ripple inset](../images/rotating_voronoi_disk/exponential-15k-voronoi-disk.jpg)<br>Pulsed exponential disk at higher resolution](../images/rotating_voronoi_disk/exponential-15k-voronoi-disk.mp4) | 15,000 | 15 s | 48.8 MiB | Finer cells in the same setup. The heated run reached simulation time 30 after 6,678 accepted steps |

All five are original H.264 MP4s at 1440 × 864. Runtime is video playback time.
