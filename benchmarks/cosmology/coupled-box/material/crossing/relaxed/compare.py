"""Compare the relaxed solve to the original accepted boundaries at fixed clock."""
from hashlib import sha256
import math
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
if (HERE.parent/"stream.py").is_file():
    sys.path.insert(0, str(HERE.parent))
import profiles
import stream
from stream import m, require


N = 64
# Original terminal record from ../stopped.py. Step 173 has no accepted state.
ERROR = 'Error: "material Picard solve failed to converge in 32 iterations"'
LAST = 172


def identical_start(text, previous):
    """Include the entire header, labels and initial fields through the final LF."""
    starts = []
    for data in (text, previous):
        require(data.isascii() and "\r" not in data, "expected ASCII with LF records")
        offset = data.find("\nSTEP 1 ")
        require(offset > 0, "missing first interval")
        starts.append(data[:offset+1])
    require(starts[0] == starts[1], "changed initial records")
    return sha256(starts[0].encode("ascii")).hexdigest()


def original(text, n, clock, end):
    """Read the already audited archive once in persistent label order."""
    count = clock*end//192
    stopped = (clock, end) == (192, 192)
    reader = m.Reader(text)
    m.check(reader.row(f"STREAM_V1 {n} {clock} {count}", 3), (m.EPS, m.GAMMA, m.K0), "model")
    for i in range(n):
        reader.row(f"INITIAL {i}", 6)
    state = reader.state(0, n)
    m.check((state.a,), (m.A0,), "initial epoch")
    yield state, None
    for j in range(1, (LAST if stopped else count)+1):
        step = m.Step(*reader.row(f"STEP {j}", 13))
        m.check(step[:5], m.factors(j, clock), "original clock")
        require(step.iterations.is_integer() and 1 <= step.iterations <= 32
                and 0 <= step.dq <= 5e-13, "original iteration record")
        for i in range(n):
            reader.row(f"LOAD {i}", 4)
        state = reader.state(j, n)
        m.check((state.a,), (step.b,), "original state epoch")
        yield state, step
    marker = ERROR if stopped else f"END {count}"
    require(next(reader.lines, None) == marker and next(reader.lines, None) is None,
            "unexpected original termination")


def history(steps, error=None):
    """Entry j-1 describes interval j, with epochs at the closing boundary."""
    return dict(steps=len(steps), completed=error is None, error=error,
                epochs=[s.b for s in steps], iterations=[int(s.iterations) for s in steps],
                residuals=[s.dq for s in steps])


def changes(peaks, j, old, new, before=None, after=None):
    """Retain the first largest absolute change and the current signed profile."""
    require(len(old.gas) == len(new.gas) == len(old.dm) == len(new.dm) > 0, "label inventory")
    signed = {}

    def record(key, value, i=None):
        require(math.isfinite(value), "nonfinite difference")
        if key not in peaks or abs(value) > peaks[key]["value"]:
            peaks[key] = dict(value=abs(value), signed=value, step=j, i=i)

    for key in m.State._fields[:7]:
        signed[key] = getattr(new, key)-getattr(old, key)
        record(key, signed[key])
    if j:
        for key in m.Step._fields:
            label = "step_"+key
            signed[label] = getattr(after, key)-getattr(before, key)
            record(label, signed[label])
    for key, field, first, second in (
            ("gas_x", "x", old.gas, new.gas), ("gas_q", "q", old.gas, new.gas),
            ("width", "h", old.gas, new.gas), ("density", "rho", old.gas, new.gas),
            ("pressure", "p", old.gas, new.gas), ("k", "entropy", old.gas, new.gas),
            ("gas_internal", "internal", old.gas, new.gas),
            ("dm_x", "x", old.dm, new.dm), ("dm_q", "q", old.dm, new.dm)):
        signed[key] = [getattr(v, field)-getattr(u, field) for u, v in zip(first, second)]
        for i, value in enumerate(signed[key]):
            record(key, value, i)
    return signed


def compare(text, previous, clock, end):
    """Apply the original gates to the new trajectory. Differences are measurements."""
    require(clock in (192, 384) and end in (128, 192), "unsupported relaxed case")
    initial = identical_start(text, previous)
    balance, states = stream.read(text, N, clock, end)
    count = clock*end//192
    # stream.read checks every load and state, but retains only iteration maxima.
    records = (line for line in text.splitlines() if line.startswith("STEP "))
    new = [m.Step(*m.Reader(line).row(f"STEP {j}", 13)) for j, line in enumerate(records, 1)]
    require(balance["passed"] and len(new) == count == len(states)-1, "relaxed inventory")
    old, peaks = [], {}
    for j, (state, step) in enumerate(original(previous, N, clock, end)):
        if j:
            old.append(step)
        signed = changes(peaks, j, state, states[j], step, new[j-1] if j else None)
    common = len(old)
    comparison = dict(boundaries=common+1, last_step=common, last_a=states[common].a,
                      max_abs=peaks, last_signed=signed)
    return dict(n=N, clock=clock, end=end, steps=count, passed=True, initial_sha256=initial,
                old=history(old, ERROR if common < count else None), new=history(new),
                comparison=comparison, balance=balance, support16=balance["support16"],
                profiles=profiles.measure(states, N, clock, end))
