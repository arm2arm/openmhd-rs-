"""Optional adapter when the sibling populations module is available.

Export sparse stellar-template mixtures plus a nebular template and line nodes.
No diffuse extinction should have been applied at this stage.
"""
import argparse
from pathlib import Path
import numpy as np

from prepare import trapezoid  # also makes the parent stellar-winds modules importable


def export(s, output, stage="cloud"):
    from populations.nebular import BALMER, LINE_ERG, LSUN, cloud, continuum_erg

    if stage not in ("stellar", "intrinsic", "cloud"):
        raise ValueError("invalid source stage")
    lib = s.lib
    j = np.searchsorted(lib.wave, 912.)
    w = np.r_[912., lib.wave[j:]]
    delta = trapezoid(w)
    f = (912.-lib.wave[j-1])/(lib.wave[j]-lib.wave[j-1])
    limit = (1-f)*lib.sed[:, j-1]+f*lib.sed[:, j]
    stars = np.column_stack((limit, lib.sed[:, j:]))*delta
    # Units per recombination. Line luminosities are already integrated.
    nebula = continuum_erg(w)*delta/LSUN
    templates = np.zeros((len(stars)+1, len(w)+len(BALMER)))
    templates[:-1, :len(w)] = stars
    templates[-1, :len(w)] = nebula
    templates[-1, len(w):] = LINE_ERG/LSUN
    wave = np.r_[w, BALMER]
    band = np.vstack((np.zeros(3), lib.response[j:]/delta[1:, None], lib.line_response))
    if not np.all(np.diff(s.mix.indptr)==4):
        raise ValueError("expected four BC03 weights per source")
    index = np.column_stack((s.mix.indices.reshape(-1,4), np.full(len(s.ids),len(stars))))
    scale = np.column_stack((s.mix.data.reshape(-1,4), s.q_gas))
    if stage == "stellar":
        scale[:, -1] = 0.
    if stage == "cloud":
        index[s.embedded] += len(templates)
        templates = np.vstack((templates, templates*cloud(wave, s.config)))
    used, idx = np.unique(index.ravel(), return_inverse=True)
    order = np.argsort(wave)
    index = idx.reshape(index.shape)
    power = templates[used][:, order]
    # Require the compact spectral representation to reproduce all three
    # intrinsic luminosities for every particle, before any diffuse transfer.
    flux = np.sum((power @ band[order])[index]*scale[..., None], axis=1)
    np.testing.assert_allclose(flux, s.bands(stage), rtol=2e-12, atol=0.)
    with output.open("xb") as f:
        np.savez_compressed(f, ids=s.ids, wave_A=wave[order], power_lsun=power,
                            band_per_power=band[order], template_index=index, scale=scale,
                            stage=stage)


if __name__ == "__main__":
    from populations import Library, Config

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("case", choices=("kinetic","thermal"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--stage", choices=("stellar","intrinsic","cloud"), default="cloud")
    args = parser.parse_args()
    cache = args.root/"dust-film/cache"/args.case
    lib = Library(args.root/"photometry")
    with np.load(cache/"0000.npz") as initial, np.load(cache/"0100.npz") as frame:
        export(lib.sources(initial, frame, Config()), args.output, args.stage)
