"""Reduce an original M01 or smooth M02 binary measurement using independent coordinates and face incidence."""
import argparse
import gzip
import json
from pathlib import Path

import check_rates
import check_shear
from records import Reader, require


def evaluate(body, arguments):
    reader=Reader(body)
    schema=reader.string()
    if arguments[0]=="shear":
        require(schema=="openmhd-m02-periodic-shear-v1","wrong shear artifact")
        return check_shear.check(reader,arguments)
    require(schema=="openmhd-m01-owner-rates-v1","wrong instantaneous artifact")
    return check_rates.check(reader,arguments)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurement",type=Path)
    parser.add_argument("arguments",nargs="+")
    args=parser.parse_args()
    raw=args.measurement.read_bytes()
    if args.measurement.suffix==".gz":
        raw=gzip.decompress(raw)
    print(json.dumps(evaluate(raw,args.arguments),sort_keys=True,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
