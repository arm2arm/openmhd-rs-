"""Compare the native Cartesian departure with every exact oriented moment."""
import argparse
from fractions import Fraction
import gzip
import hashlib
import json
import math
from pathlib import Path
import struct


LIMIT = 1e-12


def require(ok, label):
    if not ok:
        raise ValueError(label)


def pin(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def number(word):
    require(len(word) == 16 and all(c in "0123456789abcdef" for c in word), "native binary64 word")
    value = struct.unpack(">d", bytes.fromhex(word))[0]
    require(math.isfinite(value), "finite native moment or field")
    return value


def compare(model, data, wave):
    require(model["schema"] == "openmhd-c02-cartesian-departure-reference-v1", "exact reference schema")
    rows = (line.split() for line in data.decode("ascii").splitlines())
    header = ["m2c-oblique-cartesian-departure-v1", wave.capitalize(), str(model["owner_count"])]
    require(next(rows, []) == header, "same selected Cartesian geometry and wave")
    sides, snapshots, derivatives = {}, [], []
    for label, direction in (("future", 1), ("past", -1)):
        reference = model["sides"][label]
        faces = reference["faces"]
        require(reference["direction"] == direction
                and len(faces) == reference["positive_faces"]+reference["born_linear_faces"]
                and next(rows, []) == ["DEPARTURE",label,str(len(faces))], "exact departure direction and face count")
        # Compare the three polynomial degrees separately, using the
        # represented unit-box scale from the area-vector channel.
        scales = [0.] * 3
        discrepancies = [0.] * 3
        for expected in faces:
            row = next(rows, [])
            require(len(row) == 37 and row[:6] == ["MOMENT_FACE",*map(str,expected["key"])]
                    and row[6] == str(int(expected["contact_dimension"]==2)), "ordered oriented positive or born face")
            for i, (word, truth) in enumerate(zip(row[7:], (x for v in expected["directional_rates"] for x in v), strict=True)):
                expected_rate = direction * float(Fraction(truth))
                degree = 0 if i < 3 else 1 if i < 12 else 2
                scales[degree] = max(scales[degree], abs(expected_rate))
                discrepancies[degree] = max(discrepancies[degree], abs(number(word)-expected_rate))
        normalizers = [max(scale,scales[0]) for scale in scales]
        require(all(e <= LIMIT * s for e,s in zip(discrepancies,normalizers)), f"{label} oriented moment error {discrepancies}")

        volume_error = 0.
        rate_error = 0.
        volume_scale = 0.
        rate_scale = 0.
        field, tangent, mean = [], [], []
        require(len(reference["cells"]) == model["owner_count"], "complete exact volume-rate reference")
        for owner, (old, expected_rate) in sorted(reference["cells"].items()):
            row = next(rows, [])
            require(len(row) == 13 and row[:2] == ["MOMENT_CELL",owner], "owner-ordered chart and field")
            v, dv, mx, my, mz, *values = map(number,row[2:])
            expected_volume = float(Fraction(old[0]))
            volume_scale = max(volume_scale,abs(expected_volume))
            volume_error = max(volume_error,abs(v-expected_volume))
            for actual, expected in zip((dv,mx,my,mz),expected_rate,strict=True):
                want = direction * float(Fraction(expected))
                rate_error = max(rate_error,abs(actual-want))
                rate_scale = max(rate_scale,abs(want))
            b, db = values[:3], values[3:]
            mean.append(([v*x for x in b], [dv*x for x in b], [v*x for x in db]))
            field.append((v,*b))
            tangent.append(db)
        require(volume_error <= LIMIT*volume_scale and rate_error <= LIMIT*max(rate_scale,scales[0]),
                f"{label} volume or first moment rate error")
        require(next(rows, []) == ["END_DEPARTURE",label], "complete native departure")
        sums = [math.fsum(item[0][k] for item in mean) for k in range(3)]
        rates = [math.fsum(t[k] for item in mean for t in item[1:]) for k in range(3)]
        field_scale = math.fsum(abs(x) for value, _, _ in mean for x in value)
        closure_scale = math.fsum(abs(x) for _, geometry, curl in mean for x in (*geometry, *curl))
        require(max(map(abs,sums)) <= LIMIT*field_scale and max(map(abs,rates)) <= LIMIT*closure_scale,
                f"{label} volume-weighted curl mean and differentiated closure")
        sides[label] = dict(faces=len(faces),positive=reference["positive_faces"],born=reference["born_linear_faces"],
                           oriented_moment_errors=discrepancies,oriented_moment_scales=normalizers,
                           volume_error=volume_error,volume_and_first_moment_rate_error=rate_error,
                           raw_curl_integral=sums,raw_curl_integral_rate=rates)
        snapshots.append(field)
        derivatives.append(tangent)
    require(not next(rows, []) and snapshots[0] == snapshots[1], "the same metric curl at the shared epoch")
    change = max(abs(a-b) for left,right in zip(*derivatives) for a,b in zip(left,right))
    return dict(sides=sides,maximum_one_sided_field_rate_difference=change,passed=True)


def control():
    site = "0"*32
    face = [site,site,1,0,0]
    rate = [["1/8","0","0"], *([["0"]*3]*9)]
    fixture = dict(direction=1,positive_faces=0,born_linear_faces=1,
                   faces=[dict(key=face,contact_dimension=1,directional_rates=rate)],
                   cells={site:[["1","0","0","0"],["0"]*4]})
    model = dict(schema="openmhd-c02-cartesian-departure-reference-v1",owner_count=1,
                 sides=dict(future=fixture,past=dict(fixture,direction=-1)))
    rows = ["m2c-oblique-cartesian-departure-v1 Standing 1"]
    for label, direction in (("future",1),("past",-1)):
        def words(values):
            return " ".join(struct.pack(">d",v).hex() for v in values)
        rows.extend((
            f"DEPARTURE {label} 1",
            "MOMENT_FACE "+" ".join(map(str,face))+" 0 "+words([direction/8]+[0]*29),
            "MOMENT_CELL "+site+" "+words([1]+[0]*10),
            f"END_DEPARTURE {label}",
        ))
    require(compare(model,"\n".join(rows).encode(),"standing")["passed"], "signed control")
    for index, replacement, match in ((2, rows[2].replace(" 0 3fc0", " 1 3fc0"), "born face"),
                                       (6, rows[6].replace("bfc0000000000000", "3fc0000000000000"), "moment error")):
        altered = rows.copy()
        altered[index] = replacement
        require(altered != rows, "effective control mutation")
        try:
            compare(model,"\n".join(altered).encode(),"standing")
        except ValueError as error:
            require(match in str(error), "specific comparator rejection")
        else:
            raise ValueError("altered side or face accepted")
    return {"passed":True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs",type=Path)
    parser.add_argument("result",type=Path)
    parser.add_argument("--control",action="store_true")
    args = parser.parse_args()
    if args.control:
        report = control()
    else:
        root = args.inputs
        origin = json.loads((root/"origin.json").read_bytes())
        raw = (root/"native.gz").read_bytes()
        reference = (root/"reference.json.gz").read_bytes()
        require(pin(raw) == origin["native_stdout"] and pin(reference) == origin["reference"],
                "original native and reference quantities")
        data, model = gzip.decompress(raw), json.loads(gzip.decompress(reference))
        require(model["catalog_sha256"] == origin["catalog_sha256"], "same represented input words")
        report = dict(schema="openmhd-c02-cartesian-departure-comparison-v1",origin=origin,
                      **compare(model,data,origin["wave"]))
    with args.result.open("x") as stream:
        json.dump(report,stream,indent=2,sort_keys=True,allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
