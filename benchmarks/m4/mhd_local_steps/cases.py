"""Executable short-case matrix from FREEZE.md."""

BLAST = "periodic-blast-v1"
VORTEX = "periodic-orszag-tang-v1"
PROJECTED = "--projected-initial-v1"
LOCAL = "--mhd-local-steps-v1"
DUAL = "--dual-energy-v1"


def c03(fixture, n, motion, end, cap, local, command="evolve", threads="{threads}"):
    flags = [PROJECTED] + ([DUAL] if fixture == VORTEX else []) + ([LOCAL] if local else [])
    return [*flags, command, fixture, str(n), str(threads), motion, str(end), str(cap)]


def wave_cases(halving=False):
    for wave in ("standing", "travelling"):
        for n in (8, 16):
            for motion in ("fixed", "rigid"):
                base = f"{'halving' if halving else 'wave'}-{wave}-{n}-{motion}"
                for variant in ("global", "0", "1", "2"):
                    flags = ["--rigid-rest-frame"] if motion == "rigid" else []
                    yield dict(
                        name=f"{base}-{variant}", pair=base, variant=variant,
                        program="m2c-alfven", fixture=wave, n=n, motion=motion,
                        argv=[*flags, "compare-local-steps-v1", wave, "catalog.txt", "{threads}",
                              f"halving-{variant}" if halving else variant],
                        end=1/32 if halving else 1/8, tolerance=0.005,
                        **({"halving": True} if halving else {}),
                    )


def short_cases():
    yield from wave_cases()
    controls = [
        ("single-vortex-8-fixed", VORTEX, 8, "fixed", 1/64, 128),
        ("single-vortex-8-rigid-rest", VORTEX, 8, "rigid-rest", 1/64, 128),
        ("mixed-blast-16-fixed", BLAST, 16, "fixed", 1/256, 16),
    ]
    for n, end, cap in ((16, 1/16, 16), (32, 1/64, 8)):
        for motion in ("fixed", "rigid-rest"):
            controls.append((f"mixed-vortex-{n}-{motion}", VORTEX, n, motion, end, cap))
    for base, fixture, n, motion, end, cap in controls:
        single = base.startswith("single")
        for local in (False, True):
            variant = "local" if local else "global"
            yield dict(
                name=f"{base}-{variant}", pair=base, variant=variant,
                program="m2c-c03-initial", fixture=fixture, n=n, motion=motion, end=end,
                tolerance=0. if single else 0.02,
                argv=c03(fixture, n, motion, end, cap if local or single else 256, local),
                initial=[PROJECTED, "initial", fixture, str(n), "{threads}", motion],
            )
        if base in ("mixed-blast-16-fixed", "mixed-vortex-16-rigid-rest"):
            yield dict(
                name=f"restart-{base}", pair=base, variant="restart",
                program="m2c-c03-initial", fixture=fixture, n=n, motion=motion, end=end,
                argv=c03(fixture, n, motion, end, cap, True, "segment", 1),
                resume=c03(fixture, n, motion, end, cap, True, "resume"),
            )
