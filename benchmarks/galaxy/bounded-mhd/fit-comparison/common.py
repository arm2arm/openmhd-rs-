"""Shared comparison gates. Imported only after the frozen packet preflight."""

from fractions import Fraction
import json

import mpmath as mp

from algebra import load, maximum
from run import packed

LIMITS = load('freeze.json')['tolerance']
PARITY = LIMITS['baseline_and_order']
ADJOINT = LIMITS['adjoint_and_energy']
TRACE = LIMITS['trace']


class Rejected(ValueError):
    """Only these labeled checks can satisfy a reducer negative control."""


def require(ok, label):
    if not ok:
        raise Rejected(label)


def exact(actual, expected, label):
    # JSON identity distinguishes true from 1, including nested identities and indices.
    def key(obj):
        return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(',', ':'))
    require(key(actual) == key(expected), label)


def fraction(x):
    require(type(x) in (str, int, float), 'numeric type')
    return Fraction(x)


def number(x):
    v = fraction(x)
    return mp.mpf(v.numerator) / v.denominator


def mat(rows):
    require(type(rows) is list and rows and type(rows[0]) is list and rows[0], 'matrix shape')
    require(all(type(row) is list and len(row) == len(rows[0]) for row in rows), 'ragged matrix')
    return mp.matrix([[number(x) for x in row] for row in rows])


def vector(values):
    require(type(values) is list and values, 'vector shape')
    return mp.matrix([number(x) for x in values])


class Review:
    def __init__(self):
        self.errors = {}
        self.diagnostics = {}

    def record(self, name, value):
        require(name not in self.diagnostics, 'duplicate diagnostic ' + name)
        self.diagnostics[name] = packed(value)

    def gate(self, label, error, scale, limit=PARITY):
        require(label not in self.errors, 'duplicate comparison ' + label)
        require(scale > 0 and mp.isfinite(scale) and mp.isfinite(error), label + '.finite')
        scaled = abs(error) / scale
        self.errors[label] = dict(absolute=str(abs(error)), scale=str(scale),
                                  scaled=str(scaled), limit=str(limit))
        require(scaled <= mp.mpf(limit), label)

    def array(self, label, actual, expected, limit=PARITY):
        require((actual.rows, actual.cols) == (expected.rows, expected.cols), label + '.shape')
        self.gate(label, maximum(actual - expected), max(1, maximum(expected)), limit)

    def fields(self, data, ref, keys, prefix='', limit=PARITY):
        for k in keys:
            self.array(prefix + k, mat(data[k]), mat(ref[k]), limit)

    def zero(self, label, a, limit=TRACE):
        self.gate(label, maximum(a), 1, limit)
