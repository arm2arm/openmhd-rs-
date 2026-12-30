"""Independent forward caloric calculation for one REANA temperature-reader case."""

from decimal import Decimal as D, localcontext
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import subprocess as sp
import sys

# Public manufactured UV history of 798447dc4, never an external table.
FIXTURE = b"""0 1e-14 6e-15 2e-16 4e-26 5e-26 4e-27
0.25 1e-13 6e-14 2e-15 4e-25 5e-25 4e-26
0.50 4e-13 2.4e-13 8e-15 1.6e-24 2e-24 1.6e-25
0.75 1e-13 6e-14 2e-15 4e-25 5e-25 4e-26
1.0 1e-18 6e-19 2e-20 4e-30 5e-30 4e-31
"""
POINTS = {
    "cold": ("zero", "0.2", [("1e-25", 100)]),
    "atomic": ("zero", "0.2", [("1e-25", 14000)]),
    "hot": ("zero", "0.5", [("2.45e-25", 10**9)]),
    "onset": ("synthetic", "0.1", [("1e-25", 14000)]),
    "lit": ("synthetic", "0.2", [("1e-25", 14000)]),
    "later": ("synthetic", "0.5", [("2.45e-25", 45000)]),
    "empty": ("zero", "0.2", []),
    "stream": ("synthetic", "0.2", [("1e-25", 14000), ("1e-22", 14000), ("1e-25", 50000)]),
}
NEGATIVE = ("tail", "density", "nonfinite", "outside", "epoch", "profile")


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def identity(profile):
    if profile == "zero":
        return "00" * 32
    base = b"C3UV1/log10-rates/right-endpoint/unscaled/cmb-once/ionized-zero-z0/"
    payload = base + b"synthetic-v1\x01" + sha256(FIXTURE).digest() + struct.pack("<dd", 0.005, 0.05)
    return sha256(payload).hexdigest()


def forward(mode, a, rho, temperature, precision):
    """Solve charge balance at specified T, using the KWH96 adjacent-state weights."""
    with localcontext() as ctx:
        ctx.prec = precision
        t, density = D(temperature), D(rho)
        h = density * D("0.76e-6") / D("1.67262192595e-27")
        he = h * 6 / 76
        amplitude = D(0)
        if mode == "synthetic" and D(a) > D("0.1"):
            q = -4 * D(a).log10()
            left = int(q)
            knots = list(map(D, ("0.1", "1", "4", "1", "1e-5")))
            amplitude = knots[left] * (knots[left + 1] / knots[left]) ** (q - left)
        uv = [amplitude * D(k) for k in ("1e-13", "6e-14", "2e-15")]

        def boltzmann(k):
            return (-D(k) / t).exp()

        suppression = t.sqrt() / (1 + (t / 100000).sqrt())
        collisional = [D(c) * suppression * boltzmann(e) for c, e in (
            ("5.85e-11", "157809.1"), ("2.38e-11", "285335.4"), ("5.68e-12", "631515.0"))]
        alpha = D("8.4e-11") * (t / 1000) ** D("-0.2") / (t.sqrt() * (1 + (t / 10**6) ** D("0.7")))
        dielectronic = D("1.9e-3") * boltzmann(470000) * (1 + D(".3") * boltzmann(94000)) / (t * t.sqrt())
        first = D("1.5e-10") * t ** D("-.6353") + dielectronic

        def ion_charge(e):
            x, y, z = (rate + e * coeff for rate, coeff in zip(uv, collisional))
            h_ion = h * x / (x + e * alpha)
            weight_i = e * first * e * 4 * alpha
            weight_ii = y * e * 4 * alpha
            weight_iii = y * z
            charge = he * (weight_ii + 2 * weight_iii) / (weight_i + weight_ii + weight_iii)
            return h_ion + charge

        if amplitude:
            low, high = D(0), h + 2 * he
            for _ in range(360):
                mid = (low + high) / 2
                if ion_charge(mid) > mid:
                    low = mid
                else:
                    high = mid
            electrons = (low + high) / 2
        else:
            electrons = ion_charge(D(1))
        return D("1.380649e-23") * t * (h + he + electrons) * 1500000 / density


def positive(case):
    profile, a, points = POINTS[case]
    pairs = []
    worst = D(0)
    for rho, t in points:
        first = forward(profile, a, rho, t, 80)
        second = forward(profile, a, rho, t, 100)
        worst = max(worst, abs(first - second) / second)
        need(worst <= D("1e-20"), "insufficient reference precision")
        if case == "lit":
            dark = forward("zero", a, rho, t, 100)
            need(abs(second / dark - 1) >= D("0.01"), "weak UV control")
        pairs.append(struct.pack("<dd", float(rho), float(second)))
    copies = 513 if case == "stream" else 1
    material = b"".join(pairs) * copies
    proc = sp.run(["./temperature", profile, a], input=material, capture_output=True, check=True)
    metadata = json.loads(proc.stderr)
    count = len(points) * copies
    expected = dict(model="kwh96-cold-hot-v1", profile=profile, a=float(a), cells=count,
                    uv_sha256=identity(profile), input_sha256=sha256(material).hexdigest(),
                    output_sha256=sha256(proc.stdout).hexdigest())
    need(metadata == expected, "reader identity, units or stream")
    need(len(proc.stdout) == 8 * count, "size")
    values = struct.unpack(f"<{count}d", proc.stdout)
    errors = [abs(v / t - 1) for v, (_, t) in zip(values, points * copies, strict=True)]
    need(all(math.isfinite(x) and x <= 1e-10 for x in errors), "temperature error")
    return dict(case=case, metadata=metadata, max_relative=max(errors, default=0.),
                reference_change=float(worst), temperatures=values[:len(points)])


def negative(case):
    valid = struct.pack("<dd", 1e-25, 1e8)
    config = {
        "tail": ("zero", "0.2", valid + valid[:15], "record 2"),
        "density": ("zero", "0.2", struct.pack("<dd", 0., 1e8), "record 1"),
        "nonfinite": ("zero", "0.2", struct.pack("<dd", 1e-25, math.nan), "record 1"),
        "outside": ("zero", "0.2", struct.pack("<dd", 1e-25, 1.), "record 1"),
        "epoch": ("synthetic", "0", valid, "InvalidQuery"),
        "profile": ("unknown", "0.2", valid, "unknown radiation profile"),
    }
    mode, a, material, reason = config[case]
    proc = sp.run(["./temperature", mode, a], input=material, capture_output=True)
    need(proc.returncode == 1 and reason.encode() in proc.stderr, "wrong refusal")
    need(b"output_sha256" not in proc.stderr, "spurious success")
    return dict(case=case, refused=proc.returncode, reason=reason, prefix_bytes=len(proc.stdout))


if __name__ == "__main__":
    key = sys.argv[1]
    result = negative(key) if key in NEGATIVE else positive(key)
    result["executable"] = sha256(Path("temperature").read_bytes()).hexdigest()
    print(json.dumps(result, sort_keys=True, allow_nan=False))
