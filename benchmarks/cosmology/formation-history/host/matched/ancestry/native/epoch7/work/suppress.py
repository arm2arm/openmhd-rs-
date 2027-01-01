"""One controlled change inside the temporary extracted release on a worker."""
from hashlib import sha256

ORIGINAL = "66290ed69bbf54468634ecdf2f3ea2adddf41af733dc998503c818eeb1c84703"
ALTERED = "82465be75e65727e6ca581fcdd4e5038edfecb118dd913d83c93d96c478dd71b"


def suppress(root):
    path = root/"crates/galaxy-sim/src/cosmic.rs"
    source = path.read_bytes()
    if sha256(source).hexdigest() != ORIGINAL:
        raise ValueError("unrecognized release source")
    prefix, suffix = source.split(b"    fn flow(&mut self, whole: f64, strength: f64)")
    term = b"cell.tracers[OWED] += strength * dot(*lag, *g);"
    if suffix.count(term) != 1 or prefix.count(term) != 1:
        raise ValueError("unexpected gravity work terms")
    result = prefix+b"    fn flow(&mut self, whole: f64, strength: f64)"+suffix.replace(
        term, b"cell.tracers[OWED] += 0.0 * strength * dot(*lag, *g);")
    if sha256(result).hexdigest() != ALTERED:
        raise ValueError("unexpected modification")
    path.write_bytes(result)
    return dict(original=ORIGINAL, diagnostic=ALTERED, function="Universe::flow")
