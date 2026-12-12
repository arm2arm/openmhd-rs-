"""Audit explicitly measured events when only the CFL limits select cell bins."""
import math


def audit(rows, cells, cap, end, values, require):
    faces = 3*cells
    commits = posts = mixed = samples = solves = projections = 0
    worst_budget = residual = previous = start = 0.
    minimum = [math.inf, math.inf]
    intervals = []
    phase = pending_max = 0
    for i, words in enumerate(rows,1):
        require(len(words)==28 and words[0]==b"LOCAL_EVENT", "event shape")
        event,tick,ticks,sync,*counts = map(int,words[1:17])
        bins = counts[:4]
        closed, posted, shared, sampled, calls, projected, retries, pending = counts[4:]
        t, rho, p, injection, res, entropy, *budget = values(words[17:])
        require(event==i and previous<t<=end and retries==0 and injection==entropy==0.,
                "event time, closure or retry")
        require(min(bins)>=0 and sum(bins)==cells and ticks>0 and sync==int(tick==ticks),
                "CFL bin inventory or synchronization")
        if not phase:
            finest = max(b for b,n in enumerate(bins) if n)
            single = bins[finest]==cells
            steps = 1 if single else 2 << finest
            current = dict(bins=bins, phases=steps, mixed_posts=0, pending_peak=0,
                           cell_closes=0, posts=0, samples=0)
        phase += 1
        require(current["bins"]==bins and tick*steps==phase*ticks, "inconsistent dyadic schedule")
        if single:
            require((closed,posted,shared,sampled,calls,projected,pending)==
                    (cells,faces,0,2*faces,2*faces,2,0), "synchronized update")
        else:
            require(closed == sum(n for b,n in enumerate(bins) if tick % (ticks >> b)==0),
                    "cell closure incidence")
            projection = any(n and tick % (ticks >> b)==(ticks >> (b+1))
                             for b,n in enumerate(bins))
            require(projected==int(projection)+int(phase==1) and calls==faces*int(projection or sync),
                    "stage work")
            require(0<=shared<=posted<=faces and 0<=sampled<=faces and 0<=pending<=cells-closed,
                    "face and register counts")
        current["cell_closes"] += closed
        current["posts"] += posted
        current["samples"] += sampled
        current["mixed_posts"] += shared
        current["pending_peak"] = max(current["pending_peak"],pending)
        if sync:
            require(not pending and 0<t-start<=cap+2*math.ulp(end), "register or width")
            if not single:
                require(current["cell_closes"]==sum(n << b for b,n in enumerate(bins))
                        and current["posts"]==current["samples"] and posted==faces
                        and current["mixed_posts"]>0, "missing or duplicated intervals")
            current["width"] = t-start
            intervals.append(current)
            phase=0
            start=t
        previous=t
        pending_max=max(pending_max,pending)
        commits+=closed
        posts+=posted
        mixed+=shared
        samples+=sampled
        solves+=calls
        projections+=projected
        worst_budget=max(worst_budget,*map(abs,budget))
        residual=max(residual,abs(res))
        minimum=[min(minimum[0],rho),min(minimum[1],p)]
    require(previous==end and not phase, "incomplete event sequence")
    info=dict(intervals=intervals, pending_peak=pending_max,
              mixed_intervals=sum(r["phases"]>1 for r in intervals))
    return minimum,worst_budget,residual,commits,posts,mixed,samples,solves,projections,info
