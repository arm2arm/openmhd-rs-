"""Registered short histories using the unmodified or conservative source."""
import itertools


def cases(stage):
    if stage == "reference":
        for regime, field in itertools.product(("static", "expanding"), ("zero", "guide")):
            yield regime, "uniform", field, 2, True
            yield regime, "offset", field, 4, False
    elif stage == "compare":
        for regime, field, n in itertools.product(("static", "expanding"), ("zero", "guide"), (2, 4)):
            yield regime, "offset", field, n, True
        for n, work in itertools.product((2, 4), (False, True)):
            yield "expanding", "axes", "guide", n, work
    else:
        raise ValueError(stage)


def label(case):
    return "-".join(map(str, case[:4])) + ("-work" if case[-1] else "-kick")


def command(case):
    args = ["timeout", "900", "./solver", "magnetic", *map(str, case[:4])]
    return args + (["--volume-work"] if case[-1] else [])
