"""Verify archived comparison controls. Does not import candidate or oracle code."""
from collections import Counter
import json
import lzma

from records import HERE, inventory, read, require, sha


ARCHIVE = "0882409e180b02d1c53fceec7b73712345dfc56acacf101d6f8c92616a9596bd"
PIN = "cf65f5f62b9161f94330f52443da6813cbdc2f6fc558c3848fe180318f89fcd5"
PILOT = "07a7882c3f770d7a5d2431d26fb23eaa26592a4191f85a792a4a312688cd9531"
PREFIX = "om-fitck-cf65f5f6-"


def main():
    source = HERE / "fit-comparison"
    listing = (source / "SHA256SUMS").read_bytes()
    require(sha(listing) == PIN, "comparison sources")
    for entry in listing.decode().splitlines():
        digest, member = entry.split("  ")
        require(sha((source / member).read_bytes()) == digest, member)
    data = (HERE / "records/controls.json.xz").read_bytes()
    require(sha(data) == ARCHIVE, "controls")
    archive = json.loads(lzma.decompress(data))
    jobs = archive["jobs"]
    cases = read(source / "negatives.json")
    require(archive["pin"] == PIN and len(jobs) == 51 and len(cases) == 50, "inventory")
    families = {n: family for family in ("B-FIT", "B-ADJOINT") for n in inventory(family)}
    refs = {family: read(HERE / f"records/{family}.json")["cases"] for family in set(families.values())}

    def report(key, output):
        job = jobs[PREFIX + key.lower() + ".1"]
        receipt = job["receipt"].splitlines()
        raw = job["output"].encode()
        require(receipt[-1] == "complete" and "4294967296" in receipt, key)
        for pin, name in ((job["script"], "execute.sh"), (PIN, "SHA256SUMS"), (sha(raw), output)):
            require(pin + "  " + name in receipt, key)
        return raw

    pilot = report("preflight", "comparison.json")
    require(sha(pilot) == PILOT, "comparison receipt")
    counts = Counter()
    seen = set()
    for name, item in cases.items():
        result = json.loads(report(name, "report.json"))
        case = item["case"]
        family = families[case]
        reference = refs[family]["om-fit-4b4a48cd-" + case.lower() + ".1"]
        require(result["id"] == name and result["case"] == case and result["family"] == family
                and result["action"] == "control" and result["status"] == "reducer-control-only"
                and result["receipt_sha256"] == PILOT and result["receipt"] == json.loads(pilot)
                and result["reference_sha256"] == reference[1] and result["verdict"] == reference[0]
                and result["baseline"]["status"] == "reference-copy-only"
                and result["baseline"]["data_sha256"] != result["mutant_data_sha256"]
                and result["observed_rejection"] == result["expected_rejection"] == item["reject"], name)
        counts[family] += 1
        seen.add(case)
    require(counts == {"B-FIT": 32, "B-ADJOINT": 18}, "family counts")
    for family in ("B-FIT", "B-ADJOINT"):
        n = sum(families[k] == family for k in seen)
        print(f"| {family} | {n} | {counts[family]} |")


if __name__ == "__main__":
    main()
