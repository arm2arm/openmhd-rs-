#!/usr/bin/env python3
"""Verify the frozen parameters or reduce the two independently run cases."""

import argparse
import json
import math
import sys
from pathlib import Path


REGISTRATION = Path(__file__).with_name("registration.json")


def read_record(lines):
    record = {}
    for line in lines:
        key, value = line.split()
        if key in record:
            raise ValueError(f"duplicate output key {key}")
        if key == "case":
            record[key] = value
        else:
            record[key] = float(value)
            if not math.isfinite(record[key]):
                raise ValueError(f"nonfinite output {key}")
    return record


def verify_parameters(record, parameters):
    for name, value in parameters.items():
        if record[name] != value:
            raise ValueError(f"{name}: got {record[name]}, registered {value}")


def compare(gravity, control, registration):
    parameters, limits = registration["parameters"], registration["limits"]
    checks = {}

    def gate(name, value, limit, relation):
        checks[name] = {
            "value": value,
            "relation": relation,
            "limit": limit,
            "pass": value <= limit if relation == "<=" else value >= limit,
        }

    gate("uniform_acceleration", gravity["uniform_acceleration"],
         limits["uniform_acceleration_max"], "<=")
    gate("initial_core_inward_acceleration", gravity["initial_core_inward_acceleration"],
         limits["initial_core_inward_acceleration_min"], ">=")
    for name, record in (("gravity", gravity), ("control", control)):
        if record["case"] != name:
            raise ValueError(f"expected {name}, got {record['case']}")
        verify_parameters(record, parameters)
        if record["time"] != parameters["dt"] * parameters["steps"]:
            raise ValueError(f"{name} did not reach the registered endpoint")
        for metric in ("min_density", "min_pressure"):
            gate(f"{name}.{metric}", record[metric], math.nextafter(0.0, math.inf), ">=")
        for metric in ("relative_mass_error", "relative_momentum_error",
                       "relative_energy_work_error", "relative_kick_work_error"):
            gate(f"{name}.{metric}", record[metric], limits[f"{metric}_max"], "<=")
    if gravity["initial_core_mass"] != control["initial_core_mass"]:
        raise ValueError("the two cases did not start with the same core mass")
    gate("control_core_mass_relative_change",
         abs(control["core_mass"] / control["initial_core_mass"] - 1),
         limits["control_core_mass_relative_change_max"], "<=")
    gate("control_core_radial_speed_abs", abs(control["core_inward_speed"]),
         limits["control_core_radial_speed_abs_max"], "<=")
    gate("core_mass_relative_gain_over_control", gravity["core_mass"] / control["core_mass"] - 1,
         limits["core_mass_relative_gain_over_control_min"], ">=")
    gate("core_inward_speed_gain_over_control",
         gravity["core_inward_speed"] - control["core_inward_speed"],
         limits["core_inward_speed_gain_over_control_min"], ">=")
    passed = all(check["pass"] for check in checks.values())
    print(json.dumps({"id": registration["id"], "pass": passed, "checks": checks}, indent=2))
    return 0 if passed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outputs", nargs="*", type=Path)
    args = parser.parse_args()
    registration = json.loads(REGISTRATION.read_text())
    if not args.outputs:
        verify_parameters(read_record(sys.stdin), registration["parameters"])
        print(f"{registration['id']} compiled parameters match the registration")
        return 0
    if len(args.outputs) != 2:
        parser.error("provide gravity and control outputs, in that order")
    gravity, control = (read_record(path.read_text().splitlines()) for path in args.outputs)
    return compare(gravity, control, registration)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyError, OSError, ValueError, ZeroDivisionError) as error:
        sys.exit(f"invalid gas-blob input: {error}")
