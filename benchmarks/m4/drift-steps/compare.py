"""Read-only comparison of local clock events and full C03 end states."""
import hashlib
import math
import struct
import numpy as np


def require(ok, label):
    if not ok:
        raise ValueError(label)


def values(words):
    data = [struct.unpack(">d", bytes.fromhex(x.decode()))[0] for x in words]
    require(all(map(math.isfinite, data)), "nonfinite trace value")
    return data


def measure(job, raw):
    n, count, end = job["n"], job["count"], job["end"]
    cells = n**3
    faces = 3*cells
    split = job["mode"] in ("restart", "mixed")
    natural = job["mode"]=="cfl"
    local = split or natural or job["mode"] == "equal"
    blast = job["fixture"] == "periodic-blast-v1"
    it = iter(raw.splitlines())
    header = next(it).decode().split()
    schema = ("openmhd-c03-drift-half-box-clocks-v1" if split else
              "openmhd-c03-drift-local-steps-v1" if local else
              "openmhd-c03-projected-initial-cartesian-drift-hlld-evolution-v1")
    expected = [schema, job["fixture"], str(n), str(job["threads"]), job["motion"], str(count), "-"]
    require(header == expected + (["0"] if local else []), "trace method and identity")
    tag, *bits = next(it).split()
    model = values(bits)
    shift = [0., 0., 0.] if job["motion"] == "fixed" else [.5, -.25, .125]
    scale = 10. if blast else 1/math.sqrt(4*math.pi)
    mean = [10/math.sqrt(2.), 0., 10/math.sqrt(2.)] if blast else [0.]*3
    cap = end/count
    require(tag == (b"LOCAL_MODEL" if local else b"EVOLUTION") and model[:2] == [end, cap],
            "actual endpoint and cap")
    require(math.dist(model[2:-5], ([scale] + shift if local else [5/3, scale] + shift + mean))
            < 1e-14 and min(model[-5:]) > 0, "registered method, chart and scales")
    minimum = [math.inf, math.inf]
    worst_budget = residual = 0.
    posts = mixed = samples = solves = projections = commits = 0
    events = count * (4 if split else 1)
    if natural:
        from natural import audit
        events = raw.count(b"\nLOCAL_EVENT ")
        audited = audit((next(it).split() for _ in range(events)),cells,cap,end,values,require)
        minimum,worst_budget,residual,commits,posts,mixed,samples,solves,projections,schedule=audited
    elif local:
        for i in range(1, events+1):
            row = next(it).split()
            require(len(row) == 28 and row[0] == b"LOCAL_EVENT", "event shape")
            event, tick, ticks, sync, *counters = map(int, row[1:17])
            phase = (i-1) % 4 + 1
            if split:
                fine = faces//2 + n*n
                expected = [cells//2, cells//2, 0, 0,
                            (0, cells//2, 0, cells)[phase-1],
                            (0, fine, 0, faces)[phase-1], (0, 2*n*n, 0, 2*n*n)[phase-1],
                            (fine, faces-fine, fine, 0)[phase-1]]
                require(ticks > 0 and tick*4 == phase*ticks and sync == (phase == 4),
                        "mixed tick or synchronization")
                expected_projections = (2, 1, 1, 0)[phase-1]
            else:
                expected = [cells, 0, 0, 0, cells, faces, 0, 2*faces]
                expected_projections = 2
                require((tick, ticks, sync) == (1, 1, 1), "one-bin Heun")
            require(event == i and counters[:8] == expected, "bins or incidence counts")
            calls, projected, retries, pending = counters[8:]
            minimum_calls = faces if split else 2*faces
            require(minimum_calls <= calls <= minimum_calls*(2 if blast else 1)
                    and expected_projections == projected and retries == 0,
                    "Riemann count, projection count or retry")
            require((0 < pending <= cells//2) if split and phase in (2, 3) else pending == 0,
                    "pending register count")
            commits += counters[4]
            posts += counters[5]
            mixed += counters[6]
            samples += counters[7]
            solves += calls
            projections += projected
            t, rho, p, injection, res, entropy, *budget = values(row[17:])
            require(t == end*i/events and injection == entropy == 0., "physical time or closure")
            minimum = [min(minimum[0],rho), min(minimum[1],p)]
            worst_budget = max(worst_budget, *map(abs, budget))
            residual = max(residual, abs(res))
    else:
        baseline = None
        for i in range(count):
            for label in (b"predictor", b"corrector"):
                row = next(it).split()
                require(len(row) == 23 and row[:3] == [b"STAGE",str(i+1).encode(),label]
                        and int(row[5]) == faces, "stage inventory")
                t, stop, dt, cfl, res, gcl, sweep, rho, p, *fields = values(row[6:])
                require((t,stop,dt) == (i*cap,(i+1)*cap,cap) and cfl >= dt, "reference clock")
                require(max(abs(gcl),abs(sweep)) <= 1e-12 and math.dist(fields[5:],mean)/scale <= 1e-10,
                        "fixed metric and mean field")
                if baseline is None:
                    baseline = fields[:5]
                worst_budget = max(worst_budget, *(abs(a-b)/s for a,b,s in zip(fields,baseline,model[-5:])))
                minimum = [min(minimum[0],rho), min(minimum[1],p)]
                residual = max(residual, abs(res))
    require(min(minimum) > 0 and worst_budget <= 1e-10 and residual <= 1e-9, "positivity or budgets")
    snapshot = next(it).split()
    require(snapshot[:4] == [b"C03_SNAPSHOT",str(events).encode(),str(cells).encode(),str(faces).encode()]
            and values(snapshot[4:]) == [end], "endpoint")
    q = np.empty((cells, 18))
    identity = hashlib.sha256()
    for i in range(cells):
        line = next(it)
        row = line.split()
        owner = f"{303:016x}{i:016x}".encode()
        require(len(row) == 29 and row[:5] == [b"CELL",owner,b"0",b"0",b"0"], "cell ID")
        require(values(row[5:11]) == [(i//a % n + 0.5)/n for a in (1,n,n*n)]+[0.]*3, "cell position")
        q[i,:] = values(row[11:])
        identity.update(line+b"\n")
        for _ in range(6):
            poly = next(it)
            require(poly.startswith(b"POLYGON "+owner+b" "), "endpoint face")
            identity.update(poly+b"\n")
    require(next(it).split() == [b"END_SNAPSHOT",str(events).encode()] and next(it,None) is None,
            "terminal snapshot closure")
    vol, mass, magnetic = q[:,0], q[:,1], q[:,10:13]
    require(np.all(vol == 1/cells) and np.all(q[:,13:15]>0) and np.all(mass > 0)
            and np.array_equal(mass/vol, q[:,13]), "positive states and cubic volumes")
    mu = [math.fsum(vol * col) for col in magnetic.T]
    require(math.dist(mu,mean)/scale <= 1e-10, "mean field")
    denom = np.linalg.norm(magnetic,axis=1) + 1e-12 * scale
    radius = np.cbrt(3*vol/(4*np.pi))
    div = {name: float(np.sqrt(np.sum(vol*(radius*v/denom)**2)))
           for name,v in zip(("cell_ls","face_mean","face_limited"),q[:,15:].T)}
    report = dict(events=events, worst_budget=worst_budget, min_density=minimum[0],
                  min_pressure=minimum[1], max_projection=residual, divergence=div,
                  totals=[math.fsum(col) for col in q[:,1:6].T], scales=model[-5:],
                  endpoint=identity.hexdigest())
    if local:
        report.update(cell_closes=commits, posts=posts, mixed_posts=mixed, samples=samples,
                      riemann_calls=solves, projections=projections)
    if natural:
        report.update(schedule)
    fields = dict(density=q[:,13:14], pressure=q[:,14:15], velocity=q[:,2:5]/mass[:,None],
                  magnetic=magnetic)
    return report, fields


def compare(group):
    reference, fields = group["ref"]
    checks = dict(one_bin=group["global"][0]["endpoint"] == group["equal"][0]["endpoint"])
    errors = []
    for key in ("mixed32", "mixed64", "mixed128"):
        row, state = group[key]
        diff = {k:float(np.linalg.norm(state[k]-a,axis=1).sum()/np.linalg.norm(a,axis=1).sum())
                for k,a in fields.items()}
        errors.append(diff)
        checks[key] = max(diff.values()) < .005
    order = [math.log2(a["magnetic"]/b["magnetic"]) for a,b in zip(errors, errors[1:])]
    checks["order"] = min(order) >= 1.8
    checks["divergence"] = all(r["divergence"]["face_limited"] <= .1 for r,_ in group.values())
    checks["budgets"] = all(max(abs(a-b)/s for a,b,s in zip(r["totals"],reference["totals"],
                                                          reference["scales"])) <= 1e-10
                            for r,_ in group.values())
    return dict(checks=checks, errors=errors, magnetic_order=order, passed=all(checks.values()))
