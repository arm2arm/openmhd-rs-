"""Check the coupled S20 initial state against the archived periodic literal and box integrals."""
import gzip
import hashlib
import json
import math
import struct
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(word):
    require(len(word) == 16 and all(c in "0123456789abcdef" for c in word), "float word")
    x = struct.unpack(">d", bytes.fromhex(word))[0]
    require(math.isfinite(x), "nonfinite float word")
    return x


def inspect(literal, raw):
    return _inspect(literal, raw, 69, "m2c-s20-initial-v1")


def inspect_two_contacts(literal, raw):
    require(literal["schema"] == "m2c-two-contact-v1", "two-contact input schema")
    return _inspect(literal, raw, 128, "m2c-two-contact-initial-v1")


def _inspect(literal, raw, size, schema):
    sites = literal["sites"]
    original = {g["id"]: g for g in sites}
    require(literal["periodic"] is True and number(literal["t0"]) == 0 and
            list(map(number, literal["width"])) == [1.] * 3 and
            list(map(number, literal["anchor"])) == [0.] * 3 and
            all(g["winding"] == [0] * 3 for g in sites), "original periodic domain")
    rows = [line.split() for line in raw.decode("ascii").splitlines()]
    require(len(sites) == len(original) == size and len(rows) == size + 3 and
            rows[0] == [schema, str(size)] and rows[1][0] == "scales" and
            len(rows[1]) == 10 and rows[-1][0] == "integrals" and len(rows[-1]) == 4, "initial rows")
    require([r[1] for r in rows[2:-1]] == sorted(original), "exact canonical owner order")
    prm = {k: number(v) for k, v in literal["field_parameters"].items()}
    require(prm["phi"] == 0 and prm["gamma"] > 1 and prm["p"] > 0, "physical parameters")
    vel = [prm["v" + k] for k in "xyz"]
    mean = [prm["b" + k] for k in "xyz"]
    amplitude = prm["potential_amplitude"]
    modulation = math.fsum(abs(prm["rho_" + k]) for k in "xyz")
    speed2 = math.fsum(x*x for x in vel)
    scale_b = math.sqrt(math.fsum(x*x for x in mean)) + 2*math.sqrt(3)*math.tau*abs(amplitude)
    clock, dt, limit, printed_b, mass_scale, *remaining = map(number, rows[1][1:])
    require(clock == 0 and rows[1][2] == literal["dt"] and dt > 0 and limit > 0 and
            abs(printed_b - scale_b) <= 2e-15*scale_b, "positive frozen scales and clock")
    volumes, states, fields, pressures, magnetic = [], [], [], [], []
    max_thermal_error = 0.
    for r in rows[2:-1]:
        require(len(r) == 29 and r[0] == "cell", "per-cell layout")
        owner = original[r[1]]
        require(r[2:8] == owner["position"] + owner["velocity"], "original owner and trajectory words")
        x = list(map(number, r[2:]))
        pos, offset, volume = x[:3], x[6:9], x[9]
        q, a, phi, b = x[10:15], x[15:18], x[18], x[19:22]
        density, pressure, actual_vel = x[22], x[23], x[24:27]
        require(volume > 0 and q[0] > 0 and density > 0 and pressure > 0, "positive cell")
        require(prm["rho0"]-modulation-2e-13 <= density <= prm["rho0"]+modulation+2e-13 and
                abs(q[0]/volume-density) <= 2e-13*prm["rho0"], "density integral bounds")
        sine = [math.sin(math.tau*((p+d) % 1.)) for p, d in zip(pos, offset)]
        require(phi == prm["phi"] and all(abs(a[k]-amplitude*sine[(k+1)%3]*sine[(k+2)%3]) <=
                2e-14*abs(amplitude) for k in range(3)), "centroid potential or phi")
        require(all(abs(q[k+1]/q[0]-v) <= 2e-13 and abs(actual_vel[k]-v) <= 2e-13
                    for k,v in enumerate(vel)), "material momentum")
        magnetic_e = .5*volume*math.fsum(bk*bk for bk in b)
        thermal = q[4]-.5*q[0]*speed2-magnetic_e
        expected = volume*prm["p"]/(prm["gamma"]-1)
        error = abs(thermal-expected)/expected
        require(error <= 2e-12 and abs(pressure-prm["p"]) <= 2e-12*prm["p"], "stored-field thermal closure")
        max_thermal_error = max(max_thermal_error, error)
        volumes.append(volume)
        states.append(q)
        fields.append(b)
        pressures.append(pressure)
        magnetic.append(magnetic_e)
    measured = [math.fsum(comp) for comp in zip(*states)]
    m, e = measured[0], measured[4]
    volsum = math.fsum(volumes)
    bmean = [math.fsum(v*bi for v,bi in zip(volumes,axis))/volsum for axis in zip(*fields)]
    require(abs(volsum-1.) <= 2e-12 and abs(m-prm["rho0"]) <= 2e-12*prm["rho0"] and
            all(abs(b-h) <= 1e-9*scale_b for b,h in zip(bmean,mean)), "periodic box integrals")
    c0 = math.sqrt(2*e/m)
    require(all(abs(v-w) <= 2e-13*w for v,w in zip([mass_scale,*remaining],[m,m*c0,m*c0,m*c0,e])),
            "frozen solver conservation scales")
    pressure_error = max(abs(p-prm["p"]) for p in pressures)
    require(all(abs(v-w) <= 2e-14 for v,w in zip(map(number,rows[-1][1:]),[volsum,m,pressure_error])),
            "candidate summary vs cell data")
    return dict(cells=len(original),initial_time=clock,macro_interval=dt,timestep_limit=limit,volume=volsum,
                total_conserved=measured,mean_field=bmean,field_scale=scale_b,characteristic_speed=c0,
                max_pressure_error=pressure_error,max_relative_thermal_error=max_thermal_error,
                stored_magnetic_energy=math.fsum(magnetic),
                analytic_continuous_magnetic_energy=.5*math.fsum(x*x for x in mean)+.75*(math.tau*amplitude)**2)


def main():
    pins = json.loads(Path("origins.json").read_bytes())
    literal = Path("literal.json").read_bytes()
    raw = gzip.decompress(Path("native.gz").read_bytes())
    require(hashlib.sha256(raw).hexdigest() == pins["stdout"] and
            hashlib.sha256(literal).hexdigest() == pins["literal"], "original inputs")
    checked = inspect(json.loads(literal),raw)
    Path("review.json").write_text(json.dumps(dict(origins=pins,measurements=checked),sort_keys=True,
                                              indent=2,allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
