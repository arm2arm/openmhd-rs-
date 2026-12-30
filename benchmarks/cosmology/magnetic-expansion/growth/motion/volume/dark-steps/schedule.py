"""Paired uniform controls at the same finest drift width as each adaptive case."""
from plan import GRID


def extra():
    return {f"level{depth}-{steps}":["--dark-uniform",str(depth),"--"+GRID,"warm-guide","8",str(steps)]
            for steps in (32,64) for depth in (2,3,4)}
