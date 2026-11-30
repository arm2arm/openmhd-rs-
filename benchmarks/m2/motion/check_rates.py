"""Independent product-cell geometry and centered differences for the published M01 runs."""
import math

from records import require

RIGID = (2., -1., .5)
AMPLITUDE = (.05, .04, .03)


def plane(n, axis, j, product, rigid, t):
    shift = (((3*j + axis + 1) % 5) - 2) / 32 if product else 0.
    x = (j + .5 + shift) / n
    v = RIGID[axis] if rigid else AMPLITUDE[axis] * math.sin(math.tau*x)
    return x + t*v, v


def reference(n, product, periodic, rigid, t):
    cells, faces = {}, {}
    strides = (1, n, n*n)
    for owner in range(n**3):
        site, velocity, widths, centers, bounds, speeds = [], [], [], [], [], []
        for k, stride in enumerate(strides):
            j = (owner // stride) % n
            x, w = plane(n,k,j,product,rigid,t)
            limits, rates = [], []
            for sign in (-1,1):
                idx = j + sign
                if not periodic and idx not in range(n):
                    limits.append(float(idx >= n))
                    rates.append(0.)
                else:
                    neighbor, wn = plane(n,k,idx % n,product,rigid,t)
                    limits.append((x + neighbor + idx//n)/2)
                    rates.append((w + wn)/2)
            require(limits[0] < x < limits[1], "analytic plane crossing")
            site.append(x)
            velocity.append(w)
            bounds.append(limits)
            speeds.append(rates)
            widths.append(limits[1]-limits[0])
            centers.append(sum(limits)/2)
        area = [widths[(k+1)%3]*widths[(k+2)%3] for k in range(3)]
        cells[owner] = dict(site=site, velocity=velocity, volume=math.prod(widths), center=centers,
            volume_rate=math.fsum(area[k]*(speeds[k][1]-speeds[k][0]) for k in range(3)),
            centroid_rate=[sum(pair)/2 for pair in speeds],
            cubic_coefficient=math.prod(b-a for a,b in speeds))
        for k, stride in enumerate(strides):
            j = (owner // stride) % n
            for side in (0,1):
                sign = 2*side-1
                adjacent = j+sign
                if not periodic and adjacent not in range(n):
                    key = (owner, 2*k+side, ())
                else:
                    other = owner + ((adjacent % n)-j)*stride
                    if other < owner:
                        continue
                    image = tuple(adjacent//n if l == k else 0 for l in range(3))
                    key = (owner,other,image)
                require(key not in faces, "duplicate analytic face")
                normal = tuple(sign if l == k else 0 for l in range(3))
                disp = tuple((bounds[k][side] if l == k else centers[l])-site[l] for l in range(3))
                faces[key] = (area[k], normal, disp, sign*speeds[k][side])
    return cells, faces


def different(a,b):
    return max(abs(x-y) for x,y in zip(a,b,strict=True))


def check(reader, arguments):
    n = reader.count()
    product, periodic = reader.flag(), reader.flag()
    denom = reader.count()
    rigid = arguments[0] == "rigid"
    require(n == int(arguments[1]) and n in (4,8), "resolution")
    if rigid:
        require(denom == 0 and periodic and product == (arguments[2]=="product"), "rigid selection")
        times = [0., .625, 1.375, 5.25]
    else:
        require(arguments[0]=="rates" and product and periodic == (arguments[2]=="periodic") and
                denom == int(arguments[3]) and denom in (256,512,1024,2048), "difference selection")
        times = [-1/denom,0.,1/denom]
    require(reader.count() == len(times), "full time inventory")
    geometry_error = rate_error = 0.
    history = []
    windings = []
    for expected_t in times:
        t, = reader.vector(1)
        require(t == expected_t and reader.count() == n**3, "owner time or count")
        cells, faces = reference(n,product,periodic,rigid,t)
        got = {}
        winds = set()
        for owner in range(n**3):
            require(reader.count()==owner, "persistent owner order")
            pos = reader.vector(3)
            wind = reader.fields("3i")
            velocity = reader.vector(3)
            volume, = reader.vector(1)
            off = reader.vector(3)
            dv, = reader.vector(1)
            dc = reader.vector(3)
            ref = cells[owner]
            expected_winding = tuple(math.floor(x) for x in ref["site"])
            require(wind == expected_winding, "winding count")
            winds.add(wind)
            lifted = tuple(x+i for x,i in zip(pos,wind))
            center = tuple(x+c for x,c in zip(lifted,off))
            require(volume > 0 and all(0 <= x < 1 for x in pos), "physical owner")
            geometry_error = max(geometry_error, different(lifted,ref["site"])*n,
                                 abs(volume/ref["volume"]-1), different(center,ref["center"])*n)
            rate_error = max(rate_error, different(velocity,ref["velocity"]),
                             abs(dv-ref["volume_rate"])/volume, different(dc,ref["centroid_rate"]))
            got[owner] = (volume,center,dv,dc,ref["cubic_coefficient"])
        require(reader.count()==len(faces), "full independent shared-face inventory")
        seen = set()
        for _ in range(len(faces)):
            key = reader.face(n**3)
            require(key in faces and key not in seen, "unexpected shared face or wall")
            seen.add(key)
            area, = reader.vector(1)
            normal,disp = reader.vector(3),reader.vector(3)
            speed,flux = reader.vector(2)
            ar,norm,offset,u = faces[key]
            require(area>0,"positive face")
            geometry_error = max(geometry_error,abs(area/ar-1), different(normal,norm),
                                 different(disp,offset)*n)
            rate_error = max(rate_error, abs(speed-u),abs(flux/ar-u))
        history.append(got)
        windings.append([list(w) for w in sorted(winds)])
    reader.finish()
    result=dict(mode=arguments[0], arguments=arguments, resolution=n, geometry_error=geometry_error,
                instantaneous_error=rate_error, winding_vectors=windings, times=times)
    checks=dict(geometry=geometry_error<=1e-10, instantaneous=rate_error<=1e-10)
    if rigid:
        checks["crossings"] = all(abs(v*times[-1])>2 for v in RIGID)
    else:
        before,zero,after = history
        h=1/denom
        volume_error = centroid_error = remainder_error = 0.
        for i,(vol,_,dv,dc,coefficient) in zero.items():
            derivative = (after[i][0]-before[i][0])/(2*h)
            cc = tuple((b-a)/(2*h) for a,b in zip(before[i][1],after[i][1]))
            volume_error = max(volume_error,abs(derivative-dv)/vol)
            centroid_error = max(centroid_error,different(cc,dc))
            remainder_error = max(remainder_error,abs((derivative-dv)-coefficient*h*h)/vol)
        result.update(denominator=denom,volume_difference_error=volume_error,
                      centroid_difference_error=centroid_error,cubic_remainder_error=remainder_error)
        checks["cubic_remainder"] = remainder_error<1e-9
        checks["centroid_difference"] = centroid_error<=1e-7
        if denom == 2048:
            checks["finest_volume_difference"] = volume_error<=1e-7
    return dict(result, checks=checks, passed=all(checks.values()))
