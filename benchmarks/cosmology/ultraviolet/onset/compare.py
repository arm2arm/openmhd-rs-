"""One density scan and independent specific-energy checks at a single epoch."""
from math import isfinite, log, log10, sqrt
from reference import GIGAYEAR, KB, MP, X, Y, balance, need, radiation, root, state

U4 = 1.5*KB*1e4*(2*X+.75*Y)/MP
SN = U4*1e4
COLD = 1.5*KB*1e3*(X+.25*Y)/MP
GAIN = (.1*SN-.9*COLD)/(2.1*GIGAYEAR)
CHECKS = {0, 32, 64, 128, 192, 256}


class Reference:
    """Independent charge solution with caloric elimination and nested bisection."""
    def __init__(self, mode, a):
        self.q = -log10(a)
        self.lit = mode == "synthetic" and a > .1
        self.rates = radiation(self.q, self.lit)

    def loss(self, n, gas):
        atom, photo, cmb = balance(n, self.q, self.rates, gas)
        return atom-photo+cmb

    def thermal(self, n):
        def net(log_t):
            return self.loss(n, state(n, self.rates, temperature=10**log_t))
        if not self.lit:
            need(all(net(3.+5*i/64) > 0 for i in range(65)), "dark thermal sign")
            return None
        return state(n, self.rates, temperature=10**root(net, 3., 8.))

    def hot(self, n, h, factor):
        u_hot = COLD+SN/(1+1000*factor**(-.8))
        return state(n*h, self.rates, u=u_hot)

    def regulation(self, n, h, factor):
        return h*self.loss(n*h, self.hot(n, h, factor))/(GAIN*sqrt(factor))-(1-h)

    def threshold(self, name):
        if name == "thermal" and not self.lit:
            return None

        def residual(log_n):
            n = 10**log_n
            if name == "thermal":
                u = self.thermal(n)[0]
            elif name == "atomic":
                u = state(n, self.rates, temperature=1e4)[0]
            else:
                u = U4
            h = (u-COLD)/(SN/1001)
            need(0 < h < 1, "ordinary fraction")
            if name == "published":
                total = self.loss(n, state(n, self.rates, u=SN/1000))
                return total*h*h/GAIN-(1-h)
            return self.regulation(n, h, 1.)
        return 10**root(residual, -8., 4.)

    def eos(self, threshold, k):
        n = min(threshold*10**(3*k/256), 1e4)
        factor = n/threshold
        h = root(lambda f: self.regulation(n, f, factor), 2**-40, 1.)
        hot = self.hot(n, h, factor)
        u = COLD+h*(hot[0]-COLD)
        return n, h, hot[1], u, (2/3)*MP*n*1e6/X*u


def parse(log_text):
    scans, joins, ladders = {}, {}, {}
    for line in log_text.splitlines():
        kind, name, *data = line.split()
        if kind == "scan":
            k, count, gaps = map(int, data)
            need((name, k) not in scans, "duplicate inventory")
            scans[name, k] = dict(count=count, gaps=gaps, roots=[])
        elif kind == "root":
            k = int(data[0])
            lo, value, hi, residual = map(float, data[1:5])
            need(lo <= value <= hi and isfinite(residual), "bad root")
            scans[name, k]["roots"].append(dict(lo=lo, value=value, hi=hi, residual=residual,
                                                direction=int(data[5])))
        elif kind == "join":
            need(name not in joins, "duplicate join")
            n, atomic, nominal = map(float, data[:3])
            joins[name] = dict(n=n, atomic=atomic, nominal=nominal, thermal_count=int(data[3]),
                               regimes=data[4:], thermal=[])
            ladders[name] = []
        elif kind == "thermal":
            t, u, residual = map(float, data[:3])
            joins[name]["thermal"].append(dict(t=t, u=u, residual=residual, stable=data[3]=="true"))
        elif kind == "eos":
            k = int(data[0])
            row = tuple(map(float, data[1:]))
            need(len(row) == 5 and all(v > 0 and isfinite(v) for v in row), "invalid EOS")
            need(k == len(ladders[name]), "skipped density")
            ladders[name].append(row)
        else:
            raise ValueError(kind)
    for scan in scans.values():
        need(scan["count"] == len(scan["roots"]), "root count")
    for join in joins.values():
        need(join["thermal_count"] == len(join["thermal"]), "thermal inventory")
    return scans, joins, ladders


def compare(case, log_text):
    ref = Reference(**case)
    scans, joins, ladders = parse(log_text)
    failures = set()
    errors = {}

    def check(ok, label):
        if not ok:
            failures.add(label)

    def compare_value(key, actual, expected, absolute=False):
        error = abs(actual-expected) if absolute else abs(actual/expected-1.)
        errors[key] = max(error, errors.get(key, 0.))
        check(error <= (1e-9 if absolute else 1e-8), key)

    targets = {key: scans[key, -1] for key in ("atomic", "thermal")}
    for name in ("fixed", "published", "ionized", "atomic", "thermal"):
        independent = Reference("zero", 1.) if name == "fixed" else ref
        try:
            expected = independent.threshold(name)
        except ValueError as exc:
            failures.add(f"{name} reference {exc}")
            continue
        if expected is None:
            check(name not in joins and targets[name]["count"] == 0
                  and targets[name]["gaps"] == 1537, name+" unavailable")
            continue
        if name not in joins:
            failures.add(name+" missing join")
            continue
        join = joins[name]
        n = join["n"]
        compare_value("density", n, expected)
        compare_value("ordinary", join["atomic"], state(n, ref.rates, temperature=1e4)[0])
        compare_value("nominal", join["nominal"], U4)
        if name in targets:
            scan = targets[name]
            check(scan["gaps"] == 0 and scan["count"] == 1
                  and abs(scan["roots"][0]["residual"]) <= 1e-12
                  and scan["roots"][0]["direction"] != 0, name+" threshold scan")
            if scan["roots"]:
                compare_value("onset", scan["roots"][0]["value"], n*1e6*MP/X)
        ladder = ladders[name]
        need(ladder, "missing EOS")
        check(len(ladder) == (257 if name in targets else 1)
              or (name in targets and abs(ladder[-1][0]/1e4-1) < 1e-12
                  and len(ladder) <= 257), name+" ladder length")
        u = ladder[0][3]
        jump = dict(ionized=u/U4-1, atomic=u/join["atomic"]-1)
        thermal = ref.thermal(n)
        if thermal is None:
            check(not join["thermal"], name+" spurious thermal root")
        elif len(join["thermal"]) == 1:
            t = join["thermal"][0]
            check(t["stable"] and abs(t["residual"]) <= 1e-12, name+" ordinary thermal")
            compare_value("thermal_t", t["t"], thermal[1])
            compare_value("thermal_u", t["u"], thermal[0])
            jump["thermal"] = u/t["u"]-1
        else:
            failures.add(name+" ordinary multiplicity")
        join["jump"] = jump
        if name in ("atomic", "thermal", "ionized"):
            check(abs(jump.get(name, 1)) <= 1e-8, name+" pressure continuity")
        middle = "Entry" if ladder[0][2] >= 1e5 else "Ordinary"
        check(join["regimes"] == ["Ordinary", middle, "Ordinary"], name+" switch")
        slopes = []
        peak = 0.
        samples = []
        for k, row in enumerate(ladder):
            scan = scans[name, k]
            if scan["count"] != 1 or scan["gaps"]:
                failures.add(name+" regulation multiplicity")
            else:
                r = scan["roots"][0]
                peak = max(peak, abs(r["residual"]))
                check(r["direction"] == 1 and peak <= 1e-12, name+" regulation")
                compare_value("regulation_h", r["value"], row[1], True)
            if k:
                prev = ladder[k-1]
                need(row[0] > prev[0], "density ordering")
                slopes.append(log(row[4]/prev[4])/log(row[0]/prev[0]))
            if k in CHECKS:
                other = ref.eos(expected, k)
                for key, actual, target in zip(("n", "h", "hot_t", "energy", "pressure"),
                                               row, other, strict=True):
                    compare_value(key, actual, target, key == "h")
                samples.append([k, *row])
        if slopes:
            check(min(slopes) > 0, name+" nonpositive slope")
            join["slopes"] = [min(slopes), max(slopes)]
        join.update(samples=samples, peak=peak, rows=len(ladder))
    return dict(joins=joins, targets=targets, errors=errors, failures=sorted(failures))
