# Where does the change in initial gas power come from?

Registered 27 December 2026 UTC, before evaluating the material cases.
This is a reduction of the [material reference](PROTOCOL.md) and
the [earlier fixed-cell rate estimates](../common-viscosity/covariance/PROTOCOL.md)
at a = 0.25 only. Once the first step begins their geometries differ.
Keep the original time, mesh, entropy and work decisions.

## Initial velocity and force

For each of N = 16, 32, 64 use the loads L and R on a single material
layer before adding the neighbours' loads. With qₗ and qᵣ the velocities
at its two faces define

    Fm = a(L + R)
    qm = (qₗ + qᵣ)/2
    Pm = a(qₗ L + qᵣ R)
    Cm = a(qᵣ − qₗ)(R − L)/2 = Pm − qm Fm.

The factor a converts forces and powers to the supercomoving rates
used in the earlier comparison. Mass is already included. Reconstruct
Cm independently with the archived mean and face potentials, using
R − L = mN(2Φ̄ − Φₗ − Φᵣ). Require identical initial rows over the
four new clocks and matching legacy masses, original label-integrated
mean velocity q, sampled potentials and uniform-target accelerations.

Use the archived Fourier integrals for the continuous gas power Pc,
the sampled-source power Ps, force Fs and covariance Cs on smooth
targets, and the same sampled-source force F₀ on uniform targets.
Resolve the plane differences before taking any norms.

    Pm − q F₀ = (qm − q) Fm + q(Fm − F₀) + Cm
    Pm − Pc   = (qm − q) Fm + q(Fm − F₀) + q(F₀ − Fs)
                + (Cm − Cs) + (Ps − Pc)

## Shared fluxes

Take the signed right-face mass carried during the first interval
divided by the supercomoving drift. Extrapolate this rate J and
the work rate W linearly to zero interval on clocks 768 and 1536.
Repeat on 384 and 768. At N = 16 check both finest adjacent pairs
ending at clocks 6144 and 12288 as well. Use both Drift and limited
linear. The same flux crosses an interface in opposite senses for
the two adjacent cells. Define the linear work functional per cell

    B(J) = a [ Jₗ(Φₗ−Φ̄) + Jᵣ(Φ̄−Φᵣ) ].

Use the initial smooth shared mass flux Js = ρ₀ q_face /
[1 + 0.625 cos(2πu_face)] with ρ₀ the mean gas density. For each
material layer separately, set Jm = mN q_face on its two faces.
Jm can take different values across an interface because each layer
has its own uniform density. It is a diagnostic of material power
and cannot serve as a shared Eulerian flux.

    W − Pm = [W − B(J)] + B(J − Js) + B(Js − Jm) + [B(Jm) − Pm]

Retain each signed sum, the signed sum over the left half, and
the sum of absolute plane values normalized by the corresponding
continuous force or power norm. Also report signed parts per million
of that norm. Require closure, mass, momentum, energy, reflection
and archived rate checks within 10⁻¹⁴ absolute, and agreement of
positions, velocities, potentials and acceleration within 10⁻¹⁰.
This decomposition has no physical pass threshold. It preserves any
failed primary verdict and cannot establish shock heating.

## Reproduction

Stage power.py, material.py and test_power.py together. Run each
Power method separately and concurrently on REANA with one CPU,
one thread and 1 GiB. Keep the controls and receipts. After those
pass, verify the saved runs and references and replay the comparison
from this directory.

```sh
python3 -B test_power.py Power.test_NAME -v
python3 -B power.py rows
```
