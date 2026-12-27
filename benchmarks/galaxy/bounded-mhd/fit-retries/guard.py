"""Check failed B-FIT trials in the four successful support retries."""

import hashlib
from pathlib import Path
from types import ModuleType

HERE = Path(__file__).resolve().parent
SCHEMA = '555017d93d504aaf6abc40d4ff6a13f5eb905eda39f4044a86aac95d86839b61'
FIELDS = {'M', 'W_squared', 'ids', 'radius', 'reason', 'rings'}


def _schema():
    # Run only the reviewed bytes. Avoid module search paths and bytecode caches.
    path = HERE.parent / 'fit-export' / 'schema.py'
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SCHEMA:
        raise ValueError('fit-export.digest')
    module = ModuleType('frozen_fit_export')
    module.__file__ = str(path)
    exec(compile(raw, str(path), 'exec'), module.__dict__)
    return module


schema = _schema()
Rejected = schema.Rejected
need = schema.need


def routes(index):
    raw = (HERE.parent / 'fit' / 'cases.json').read_bytes()
    need(schema.sha(raw) == schema.CASES, 'registry.digest')
    need(schema.sha(index) == schema.INDEX, 'index.digest')
    cases = schema.decode(raw)
    records = schema.decode(index)['cases']
    result = {}
    for ring, failures in ((4, 1), (6, 2)):
        for field in ('A', 'phi'):
            case = f'support-ring{ring}-{field}'
            rec = cases[case]
            verdict, digest, _ = records['om-fit-4b4a48cd-' + case.lower() + '.1']
            need(rec['family'] == 'B-FIT' and rec['kind'] == 'support'
                 and rec['input'] == f'ring{ring}' and rec['field'] == field
                 and rec['expect'] == verdict == 'map', 'registry.route')
            result[case] = dict(reference_sha256=digest, failed_indices=list(range(failures)))
    return result


def bind(case, index, reference):
    table = routes(index)
    need(case in table, 'case.scope')
    route = table[case]
    need(schema.sha(reference) == route['reference_sha256'], 'reference.digest')
    ref = schema.decode(reference)
    trials = ref['attempts']
    need(ref['verdict'] == 'map' and len(trials) == 1 + len(route['failed_indices']),
         'reference.route')
    for i, trial in enumerate(trials):
        need((trial['rings'], trial['radius']) == (2 + 2*i, 4 + 2*i), 'reference.order')
        if i in route['failed_indices']:
            need(trial.keys() == FIELDS and trial['reason'] == 'surplus', 'reference.failure')
        else:
            need('reason' not in trial and trial['audit']['verdict'] == 'admissible',
                 'reference.final')
    return route, trials


def check(case, index, reference, export):
    """Use original bytes throughout. The final QR and map require the separate reducer."""
    route, trials = bind(case, index, reference)
    wrapper = schema.decode(export)
    need(type(wrapper) is dict and wrapper.keys() == {'case', 'manifest', 'data'}, 'wrapper.keys')
    need(wrapper['case'] == case, 'wrapper.case')
    need(wrapper['manifest'] == schema.FIT, 'wrapper.manifest')
    data = wrapper['data']
    need(type(data) is dict and data.get('verdict') == 'map', 'data.verdict')
    for i, actual, model, where in schema.sequence(data.get('attempts'), trials, 'data.attempts'):
        need(type(actual) is dict, 'object:' + where)
        # Bind the order before inspecting the candidate's reasons or payloads.
        for key in ('rings', 'radius', 'ids'):
            schema.walk(actual.get(key), model[key], where + '.' + key)
        if i in route['failed_indices']:
            schema.walk(actual, model, where)
        else:
            need('reason' not in actual, 'reason:' + where)
    return dict(status='retry-schema-only', case=case, verdict='map', **route,
                final_index=len(trials) - 1, candidate_sha256=schema.sha(export))
