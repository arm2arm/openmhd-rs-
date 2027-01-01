# OpenMHD-RS New Year 2027 showreel

**What Rust can do — a 75-second Full HD film from real OpenMHD-RS outputs.**

[![Ideal MHD in 3D — 64³ Orszag–Tang vortex on a 3D panel](OpenMHD-RS-NewYear-2027-poster-focus.jpg)](OpenMHD-RS-NewYear-2027-FullHD-1080p-music.mp4)

**[Download the Full HD 1080p film with original score](OpenMHD-RS-NewYear-2027-FullHD-1080p-music.mp4)** · 1920 × 1080, 30 fps, H.264 yuv420p + AAC-LC stereo 48 kHz, 75 s, −14.5 LUFS, true peak −1.3 dBFS

The [silent master](OpenMHD-RS-NewYear-2027-FullHD-1080p.mp4) is still kept for custom audio or voice-over. Also in this folder:

| File | Format | Use |
| --- | --- | --- |
| `OpenMHD-RS-NewYear-2027-FullHD-1080p-music.mp4` | 1920 × 1080, 30 fps, 75 s, H.264 + AAC stereo | **Main LinkedIn video post — with original score** |
| `OpenMHD-RS-NewYear-2027-FullHD-1080p.mp4` | 1920 × 1080, 30 fps, 75 s, H.264, silent | Silent master for custom sound |
| `OpenMHD-RS-NewYear-2027-soundtrack.wav` | 48 kHz stereo, 16-bit PCM, 75 s | Standalone score master (14.4 MB) |
| `OpenMHD-RS-NewYear-2027-soundtrack.m4a` | AAC-LC stereo 48 kHz, 256 kb/s | Lightweight standalone score (2.3 MB) |
| `OpenMHD-RS-NewYear-2027-poster-focus.jpg` | 1920 × 1080 | Video thumbnail / still post |
| `OpenMHD-RS-NewYear-2027-poster-graph.jpg` | 1920 × 1080 | Knowledge-graph still |
| `Orszag-Tang-2027-4x5-poster.png` | 1080 × 1350 | Bonus portrait still for mobile feed |
| `Orszag-Tang-2027-1x1-poster.png` | 1080 × 1080 | Bonus square still |
| `OpenMHD-RS-NewYear-2027-provenance.json` | JSON | Silent-film hash, scene timing, source hashes, on-screen milestones |
| `OpenMHD-RS-NewYear-2027-audio-verification.json` | JSON | Music-film hash, stream metadata, loudness, decode and fast-start checks |
| `OpenMHD-RS-NewYear-2027-soundtrack.json` | JSON | Score structure, sync points, bus gains, limiter and section levels |

## Why this film exists

The first draft used only the 64³ Orszag–Tang vortex from the archived
[C03 Drift run](https://github.com/arm2arm/openmhd-rs-/blob/e998189340c6534dfc82b909d95536c7db126f2c/tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
because it was already verified, three-dimensional, magnetic, and visually
striking. That undersold the project. This film replaces the single-window
draft with a six-act trailer that shows the range of the Rust code base from
ideal MHD to moving meshes, galaxies, cosmology, gravity, and the knowledge
graph.

## Running order

| Time | Act | What is on screen |
| --- | --- | --- |
| 0:00–0:06 | Cold open | `OPENMHD-RS` / `2026 → 2027`, serif line “What Rust can do.”, dimmed looping vortex behind |
| 0:06–0:18 | 01 · Ideal MHD in 3D | 3D-framed vortex panel flies in, zooms toward the viewer, pulls out; 64³ periodic mesh, 13 native snapshots, B = curl A, 0.17–1.96% field error across all 12 full-period wave families |
| 0:18–0:37.5 | 02 · Capabilities | Six 3D-framed looping windows fly in as a wall. The camera pushes into each in turn, holds, then pulls back: Adaptive Voronoi mesh → Rotating Voronoi disc → Galaxies & stellar winds → Cosmic web → Gravity in 3D → Ideal MHD in 3D |
| 0:37.5–0:50.5 | 03 · The 2026 sprint | Kinetic milestone cards and a filling timeline: 27 Nov M2b · 08 Dec M2c · 12 Dec gas + dark matter · 13 Dec galaxies, winds and dust · 26 Dec 12/12 wave families · 30 Dec 135/144 roadmap decisions |
| 0:50.5–1:02.5 | 04 · Knowledge graph | The real graph-evolution animation in a 3D frame, a reactive node-link background, and counters: 3,714 commits · 204,568 lines of Rust · 115 works & named methods · 54 components tracked |
| 1:02.5–1:15 | Finale | Panels return as a 3D wall, `2027` zooms over them, end card: “Here’s to a year of beautifully resolved chaos.” and the repository URL |

All six capability windows are decoded to 30 fps and wrapped in a 10-second
seamless loop (0.5 s cross-fade at the wrap), so every panel keeps playing
while it sits in the wall or flies forward. The knowledge-graph clip plays
one way for 10.5 seconds, from the late growth phase to the final 26 December
snapshot. The main film carries an original score; the silent master is kept
for custom audio or voice-over. LinkedIn autoplays muted, so the opening title
and captions still read without sound.

## Original score

The soundtrack is original and fully synthesized in NumPy — no samples, no
library music and no copyright issues. It runs at **120 BPM** with a half-time
epic feel, in **D minor**, and resolves to **D major** for the New Year finale.
Layers include detuned additive saw pads, staccato strings, brass lead and
horn harmonies, sub and plucked bass, piano/glass/bell arpeggios, taiko-style
kicks, snares, hats, cymbals, sub booms, noise risers, whooshes and a
convolution hall reverb with ping-pong echoes.

| Time | Score cue |
| --- | --- |
| 0:00–0:06 | Low D-minor drone and airy pad, three distant bells, reverse swell and riser into the first hit |
| 0:06–0:18 | Impact, soft heartbeat, 8th-note bass pulse and the first brass statement over Dm → Bb → C |
| 0:18–0:37.5 | Driving hybrid action: Dm → Bb → F → C → Dm → Bb → A, 8th/16th string ostinato, full drums, brass theme. Reverse swells, whooshes and taiko accents land on each window transition (20.6, 23.15, 25.7, 28.25, 30.8, 33.35 s) |
| 0:37.5–0:50.5 | Forward sprint over Bb → F → C → Dm → Bb → C; a bright glass-bell arpeggio lands on every milestone card (38.1, 40.0, 41.9, 43.8, 45.7, 47.6 s); snare roll and riser into the graph act |
| 0:50.5–1:02.5 | Ethereal dip: lush F → C → Dm → Bb → C pads, 16th-note glass and bell arpeggios, soft heartbeat, choir-like lead; toms, snare, reverse swell and riser build from 60.5 s |
| 1:02.5–1:15 | Finale: Bb → F → C lift, then a D-major impact at 68.0 s with brass, choir, bells and sub; the chord rings out and fades from 73.55 s |

Mastering is done with a calibrated look-ahead limiter rather than a dynamic
normalizer, so the quiet open and ethereal graph act stay dynamic: **−14.5
LUFS integrated, 7.6 LU loudness range, −1.3 dBFS true peak** (measured on the
final AAC stream). The video stream is copied bit-for-bit from the silent
master; only AAC-LC 256 kb/s audio is added.

## The six windows

| Window | Source | Honest scope |
| --- | --- | --- |
| Ideal MHD in 3D | [4K Orszag–Tang film](../orszag_tang_vortex/Orszag-Tang-4K.mp4), C03 Drift run `bdeda42e1f` | 64³ fixed periodic mesh, vector-potential MHD, field lines retraced between 13 snapshots |
| Adaptive Voronoi mesh | [Refinement comparison](../orszag_tang_mesh/refinement-comparison.mp4) | Passive mesh replay driven by the OpenMHD-RS planar Orszag–Tang flow; 1,152 cells grow to 1,254 over one orbit |
| Rotating Voronoi disc | [Exponential disc, 15,000 cells](../rotating_voronoi_disk/exponential-15k-voronoi-disk.mp4) | 2D ideal-gas hydro on a moving mesh; reflecting walls, no magnetic field |
| Galaxies & stellar winds | [Star formation and vertical gas flow](../stellar-winds/flows.mp4) | Non-magnetic galaxy ISM solver; mock HST starlight, cooling, stars, paired winds |
| Cosmic web | [Planar gas and dark matter](../c1_gas_20261212/gas.mp4) | Non-magnetic planar C1 experiment; 50 Mpc/h box, 64² initial gas sites, 4,918 gas cells at z = 0 |
| Gravity in 3D | [Collisionless galaxy merger](../nbody_merger_100/particles-density-voronoi.mp4) | Rust direct N-body trajectory; Voronoi cells reconstructed with SciPy/Qhull |

## On-screen milestones and sources

| On-screen claim | Source |
| --- | --- |
| 27 Nov: M2b static MHD operators pass their scoped checks | [M2b acceptance record](../../../tests/reference/m2b_static_operators/acceptance.json) and [Fourier measurements](../../galaxy/M2B_STATIC_OPERATORS.md) |
| 08 Dec: M2c scoped close; regular fixed and rigid C02 wave families on one executable | [M2c gate status](../../galaxy/M2C_GATE_STATUS.md) and [scoped close](../../../tests/reference/m2c_oblique_wave/m2c-scoped-close-20261208/scoped-close.json) |
| 12 Dec: 64² planar cosmological box adapts to 4,918 gas cells by z = 0 | [C1 planar gas results](../../../benchmarks/cosmology/planar-gas/README.md) |
| 13 Dec: 500 Myr disc comparison with cooling, stars, vertical winds and mock-HST dust | [Stellar winds and dust movies](../../../benchmarks/galaxy/stellar-winds/README.md) and [dust movie](../../../benchmarks/galaxy/stellar-winds/DUST_MOVIE.md) |
| 26 Dec: all 12 full-period wave families pass; 64³ field errors 0.170–1.958%; M5 release archived | [Full-period matrix](../../../benchmarks/m2/deforming-ladder/c4/README.md) and [M5 release](../../M5_RELEASE.md) |
| 30 Dec: 135 of 144 roadmap decisions checked; all 92 core & release items; matched 3D IC closed with limits on record | [Roadmap](../../ROADMAP.md) and [current status](../../../AGENTS.md) |
| 26 Dec graph snapshot: 3,714 commits, 204,568 lines of Rust, 115 works & methods, 54 components; ≈88,400 core-hours to 25 Dec | [Knowledge graph](../../KNOWLEDGE_GRAPH.md) and [graph images](../knowledge_graph/) |

These are selected milestones with scoped results. Failed limits and open
items stay recorded in the repository; the film carries a footnote saying
so.

## Suggested LinkedIn post

> 2026 was the year we taught a Rust solver to move the mesh, bend a magnetic
> field, grow a galaxy, and map its own knowledge graph.
>
> Here is 75 seconds of what OpenMHD-RS can do — ideal MHD in 3D, moving
> Voronoi meshes, a rotating disc, galaxies with winds, a cosmic web, and a
> collisionless merger. All playing in a loop, with an original score, all
> built in the open.
>
> Wishing you a 2027 full of curiosity, courage, and beautifully resolved
> chaos. 🎆
>
> github.com/arm2arm/openmhd-rs-
>
> #RustLang #Astrophysics #MHD #Simulation #OpenSource #NewYear2027

Shorter alternative:

> Six simulations. One Rust solver. A new year of beautifully resolved chaos.
> Happy 2027 from OpenMHD-RS. 🎆

## Provenance

- Film workflow: REANA `openmhd-newyear2027-promo-fullhd-1231`, run `1`,
  workflow UUID `28e8e8f7-de81-49bd-aacd-679b3fb19b63`. It reassembled and
  SHA-256-checked the seven chunked source clips, decoded them to 800 × 450
  panel tiles, rendered 2,250 frames in software, and encoded with FFmpeg
  libx264. The render job started at 17:31:49 UTC and the workflow finished
  at 17:34:11 UTC on 31 December 2026.
- Bonus portrait and square posters: REANA `openmhd-newyear2027-preview-1231c`
  (C03 vortex panels rendered from the archived 64³ snapshots with a portable
  CPU ray-marcher).
- Silent master: 1920 × 1080, 30 fps, 2,250 frames, 75.0 s, H.264 High,
  yuv420p, fast start, 60,787,905 bytes. SHA-256 is in
  `OpenMHD-RS-NewYear-2027-provenance.json`.
- Music workflow: REANA `openmhd-newyear2027-promo-music-1231`, run `1`,
  workflow UUID `15c5b431-ba0f-49d3-a11f-65c16cc5e4ff`, finished 18:06:07 UTC
  on 31 December 2026. It reassembled and SHA-256-checked the silent master,
  synthesized the 75 s score in NumPy (about 4 s), wrote the WAV and M4A, and
  muxed AAC-LC 256 kb/s audio without re-encoding the video stream.
- Music film: 1920 × 1080, 30 fps, 2,250 video frames, 75.0 s, H.264 High +
  AAC-LC stereo 48 kHz, fast start, 63,262,638 bytes. Hash, stream details,
  loudness and decode checks are in
  `OpenMHD-RS-NewYear-2027-audio-verification.json`; score structure, sync
  points, bus gains and limiter settings are in
  `OpenMHD-RS-NewYear-2027-soundtrack.json`.
- Source clips were taken unchanged from this repository; their SHA-256
  digests are in the provenance JSON.
- Fonts: Instrument Serif, Manrope and JetBrains Mono (SIL Open Font License).
  Every music layer is synthesized from sine/additive oscillators and filtered
  noise; no third-party audio samples are used.

## Boundaries

This is an outreach film, not a validation record. The galaxy disc and
cosmic-web clips use separate non-magnetic solvers. The N-body Voronoi cells
are a reconstruction from Rust gravity trajectories, not the Rust moving-mesh
evolution. The adaptive-mesh movie is a passive replay of the OpenMHD-RS
planar MHD flow. The film does not claim a general magnetized galaxy
formation run. See the repository [roadmap](../../ROADMAP.md) and
[core solver limits](../../CORE_SOLVER_LIMITS.md) for scope, failed checks and
open work.
