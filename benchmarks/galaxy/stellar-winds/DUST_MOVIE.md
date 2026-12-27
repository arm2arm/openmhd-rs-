# Starlight through dust over 500 million years

[Play the movie](../../../docs/images/stellar-winds/dust-film.mp4) ·
[Final images and dust model](DUST.md) · [Initial conditions](PROTOCOL.md)

Both columns start from the same rotating galaxy. The left model reserves
25% of the supernova energy for paired kicks. The right uses thermal feedback
alone. The upper views look down the rotation axis and the lower views look
along the disc plane. Each panel spans 30 kpc horizontally. The bulge centre
tracks the galaxy while the viewing directions stay fixed.

The mock Hubble colours come from F555W, F438W and F336W in red, green
and blue. The maps include the old bulge, the initial stellar disc and
new stellar populations. The same colour gains and brightness scale apply
throughout. The bright knots represent populations of stars. The comparison
shows starlight, while the [gas movies](README.md#reading-the-movies) show
vertical gas motion.

The [fivefold repeat](fivefold/README.md) uses the same views, spectra and
measurements. It extends the optical depth table for the densest sightlines.

## How to read the percentages

Each percentage is the fraction of direct F555W light removed by dust,
summed over that panel before the display stretch. The first snapshot has
no star-forming or sufficiently cold gas under the [dust prescription](DUST.md).
The rise during the first 5 Myr reflects this initial selection. The calculation
assigns dust from gas metals at each output and does not model grain formation
or destruction.

<!-- replay: python3 film_record.py table movie_rows -->
| Myr | Winds face-on | Winds edge-on | Thermal face-on | Thermal edge-on |
|---:|---:|---:|---:|---:|
| 0 | 0.0% | 0.0% | 0.0% | 0.0% |
| 5 | 20.8% | 71.0% | 19.8% | 66.6% |
| 50 | 19.5% | 74.6% | 18.9% | 71.2% |
| 100 | 21.5% | 74.4% | 20.3% | 71.0% |
| 200 | 23.3% | 75.7% | 22.0% | 71.7% |
| 300 | 24.0% | 74.6% | 22.1% | 68.8% |
| 400 | 25.6% | 73.2% | 26.0% | 69.1% |
| 500 | 25.9% | 71.8% | 26.0% | 67.4% |

These are sampled measurements. The two runs also differ in their thermal
regulation. They cannot establish a general effect of winds on extinction.

## Saved states and playback

The original lightweight movie frames omit bulge positions, gas generators
and gas metal masses. Two separate REANA workflows used the
[original executable](evidence.json) and wrote a complete restart every
5 Myr. The [replay driver](replay_disc.sh) advances from one saved state to
the next. Each case requests one process with 16 Rayon threads and 4 GiB.
The workflow names are `oc3-mwd4dfb05-kinetic.1` and
`oc3-mwd4dfb05-thermal.1`. The executable and environment image hashes
match the [initial run record](evidence.json).
All 202 frame hashes, both unrounded histories and both final checkpoint
hashes match the original runs. The foreground columns at 500 Myr match
the still images exactly. Across the 200 dusty states, reconstructed gas
volumes agree with the saved values within 6 × 10⁻⁸ relative. The largest
absolute difference on the 10,000 independently checked rays was below
6 × 10⁻⁸ M☉ kpc⁻².

At each of the 101 times per run, [movie_columns.py](movie_columns.py)
computes the actual foreground column to every stellar population using
the instantaneous Voronoi mesh. It verifies gas volumes and compares a
sample of sightlines against the independent nearest-site calculation.
The [recorded rows](movie_rows/) include the checkpoint hashes and two
pairs of direct and intrinsic F555W luminosities per Hz in solar units,
face-on followed by edge-on. The table uses only those measured times.

The smooth movie advances by 1 Myr per video frame, with 25 frames per
second and short holds at both endpoints. For the four frames between each
pair of outputs, [dust_movie.py](dust_movie.py) follows stellar identifiers
and uses cubic Hermite interpolation with positions and velocities in
the bulge frame. Each star's foreground column varies linearly between
the two measurements. A new population first appears at or after its
recorded birth time. Between birth and its first sample, the rendering
uses the first saved velocity to extrapolate its position backwards and
holds its first measured dust column. The spectra use the age at the
displayed time. Intermediate images are for playback only.

Subpixel deposition divides flux among adjacent pixels. As in the
[stills](DUST.md), projected neighbour distances set Gaussian smoothing
widths between 32 and 200 pc. The movie blends adjacent widths continuously
to reduce flicker. Pixel sampling and smoothing therefore differ slightly
from the stills. Both views use the same measured dust columns at 500 Myr.

## Reproduction

Use the [original inputs](README.md#reproduction), including the matching
Linux executable named `disc`, and the [extinction table](DUST.md#checks-and-reproduction).
Generate the reference hashes with `python3 film_record.py manifests .`.
Start the two cases concurrently on REANA in separate fresh workspaces.
Supply each with `disc`, `replay_disc.sh` and its own manifest.
Use `bash replay_disc.sh kinetic` and `bash replay_disc.sh thermal`.
Under `STATES/kinetic` and `STATES/thermal`, retain the respective
`snapshots` directories, `checksums` and `history.tsv`. The inputs in
`RUNS` are the original frame directories. For postprocessing run

```sh
for case in kinetic thermal
do
  python3 movie_columns.py RUNS STATES cache "$case" 0 100
done
python3 dust_movie.py cache FILTERS mw31.dat maps --workers 4
python3 film_record.py collect STATES cache maps rebuilt
python3 film_record.py table rebuilt
python3 dust_film.py maps dust-film.mp4 --compact
python3 dust_film.py maps full.mp4
python3 dust_film.py maps face.mp4 --view face
python3 dust_film.py maps edge.mp4 --view edge
python3 dust_film.py maps snapshots.mp4 --measured --compact
```

The last command holds each measured time for five frames without
interpolating motion or extinction. The encoder uses FFmpeg with libx264,
a 25 fps time base and no audio.
