"""Replay native D–E tick-bin integrals against a previously reviewed S20 trajectory."""
import argparse
import gzip
import hashlib
import json
import math
from fractions import Fraction as F
from pathlib import Path

from compare_coupled_branches import ABSENT, CHANNELS, exact, integrate, records
from review_event_initial import require

EPS = F(1, 1 << 52)
MIN_SUBNORMAL = F(1, 1 << 1074)


class PhysicalRecords:
    """Feed the original parser its original rows, collecting the added bins at each step end."""

    def __init__(self, stream):
        self.stream = stream
        self.raw_hash = hashlib.sha256()
        self.bins = []
        self.last_tag = b""

    def readline(self):
        while True:
            line = self.stream.readline()
            self.raw_hash.update(line)
            tag = line.partition(b" ")[0]
            if tag != b"DE_BIN":
                if self.bins:
                    require(tag in (b"INTERVAL", b"COVERAGE"), "bins must finish an accepted step")
                self.last_tag = tag
                return line
            require(self.last_tag == b"FACE" and len(self.bins) < 2, "bin placement or count")
            row = line.split()
            require(len(row) == 41, "bin field count")
            self.bins.append((tuple(map(int, row[1:5])), tuple(map(exact, row[5:]))))

    def take(self, left, right):
        middle = (left + right) // 2
        expected = [(left, right, a, b) for a, b in ((left, middle), (middle, right)) if a < b]
        require([tags for tags, _ in self.bins] == expected, "complete ordered native tick bins")
        result, self.bins = self.bins, []
        return result


def float_enclosure(value):
    nearest = float(value)
    represented = F.from_float(nearest)
    if value == represented:
        return (represented, represented)
    direction = math.inf if represented < value else -math.inf
    other = F.from_float(math.nextafter(nearest, direction))
    return tuple(sorted((represented, other)))


def check_bin(face, tags, h, tick_length, words):
    left, right, begin, end = tags
    require(left <= begin < end <= right and h > 0 and tick_length > 0, "positive nested bin")
    a, b = F(begin - left, right - left), F(end - left, right - left)
    share = b - a
    residual = h - tick_length * (right - left)
    require(len(words) == 36, "binary64 bin values")
    require(tuple(words[:2]) == float_enclosure(residual), "signed step-duration enclosure")
    def upper_word(value):
        return F.from_float(math.nextafter(float(value), math.inf))

    upper_share = F(1) if share == 1 else upper_word(share)
    upper_duration = upper_word(max(abs(r) for r in words[:2]) * upper_share)
    peaks = {}
    positive_area = False

    def compare(label, measured, reference, scale):
        error = abs(measured - reference)
        if scale == 0:
            require(measured == reference == 0, "zero " + label)
        else:
            require(error <= 128 * EPS * scale + 4 * MIN_SUBNORMAL, "rational " + label)
        peaks[label] = max(peaks.get(label, F(0)), error / scale if scale else F(0))

    for k, (old, predicted) in enumerate(zip(face.old, face.predicted)):
        magnitude = max(abs(old), abs(predicted))
        signed, absolute = integrate(old, predicted, h, a, b)
        if k == 8:
            require(old >= 0 and predicted >= 0 and words[2] >= 0, "nonnegative area")
            positive_area = signed > 0
            bound = words[3]
            compare("area", words[2], signed, h * share * magnitude)
        else:
            bound = words[28 + k]
            require(words[12 + k] >= 0, "nonnegative absolute net flux")
            compare("signed_flux", words[4 + k], signed, h * share * magnitude)
            compare("absolute_net_flux", words[12 + k], absolute, h * share * magnitude)
            correction = share * face.gcl[k]
            compare("gcl", words[20 + k], correction, abs(correction))
        required = abs(residual) * share * magnitude
        limit = upper_word(upper_duration * magnitude) if required else F(0)
        require(required <= bound <= limit, "physical clock-weight bound")
    return peaks, positive_area


def verify(folder):
    def load(name):
        return json.loads((folder / name).read_bytes())

    original, acquired = load("original-acquisition.json"), load("native-acquisition.json")
    prior, native_result = load("original-review.json"), load("native-result.json")
    archived_index = load("original-index.json")
    case, old_case = native_result["case"], load("original-case.json")
    def sha(name):
        return hashlib.sha256((folder / name).read_bytes()).hexdigest()

    require(
        all(a["complete"] is True for a in (original, acquired))
        and archived_index["native_workflow"] == prior["origins"]["candidate"] == original["uuid"]
        and archived_index["members"]["review/outputs/review.json"] == sha("original-review.json")
        and archived_index["members"]["native/inputs/case.json"] == sha("original-case.json")
        and archived_index["members"]["native/acquisition.json"] == sha("original-acquisition.json")
        and original["raw_sha256"] == prior["origins"]["stdout"]
        and acquired["uuid"] != original["uuid"]
        and case["build"] == acquired["parent"]
        and case["args"] == ["--exposure-bins", *old_case["args"]]
        and case["program"] == old_case["program"] == "m2c-event-initial"
        and native_result["returncode"] == 0 and native_result["timed_out"] is False
        and sha("native-result.json") == acquired["result"]
        and sha("native.gz") == acquired["compressed_sha256"],
        "native acquisitions, original stage review and identical trajectory arguments",
    )
    require(sha("literal.json") == prior["origins"]["literal"], "reviewed initial generators")
    ids = sorted(g["id"].encode("ascii") for g in load("literal.json")["sites"])
    require(len(set(ids)) == len(ids) == 69, "S20 owners")
    key = (*ids[3:5], (0, 0, 0))
    intervals = bins = positive = 0
    worst = {}
    with gzip.open(folder / "native.gz", "rb") as body:
        physical = PhysicalRecords(body)
        replay = records(physical, prior)
        header = next(replay)
        tick_length = header["duration"] / (1 << header["bits"])
        for step in replay:
            intervals += 1
            for tags, values in physical.take(step.left, step.right):
                errors, occupied = check_bin(step.faces.get(key, ABSENT), tags, step.h, tick_length, values)
                bins += 1
                positive += occupied
                for name, ratio in errors.items():
                    worst[name] = max(worst.get(name, F(0)), ratio)
        require(physical.raw_hash.hexdigest() == acquired["raw_sha256"] == native_result["stdout_sha256"],
                "complete new native stream")
    require(intervals == prior["measurements"]["intervals"] and 0 < positive < bins,
            "accepted interval count and both positive and absent face bins")
    return dict(schema="m2c-native-tick-bin-replay-v1", passed=True,
                native=acquired["uuid"], native_build=acquired["parent"], native_source=case["source"],
                baseline=original["uuid"], baseline_review=archived_index["review_workflow"],
                baseline_stdout=original["raw_sha256"], stdout=acquired["raw_sha256"],
                intervals=intervals, ticks=1 << header["bits"], bins=bins, positive_area_bins=positive,
                channels=list(CHANNELS), largest_scale_relative_error={k:float(v) for k,v in worst.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(verify(args.folder), sort_keys=True, indent=2, allow_nan=False) + "\n")
