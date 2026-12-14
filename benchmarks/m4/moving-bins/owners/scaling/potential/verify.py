"""Audit one-node MPICH payloads and compare every rank with serial."""
import gzip
import json
import math
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.extend([str(HERE.parent), str(HERE.parent / "fits")])
from fit_run import gas_trace
from run import require, science, sha

SOURCE = "68c99279c2eea5dc38b988904be72df2f4f527ff"
REFERENCE = (HERE / "../../../../../../tests/reference/m3_potential_halo").resolve() / SOURCE[:10]
CASES = {
    # Side, ranks, workers per rank, mode
    "s8": (8, 1, 1, "serial"), "s16": (16, 1, 1, "serial"),
    "gas": (4, 1, 1, "serial"), "irr": (4, 4, 2, "potential"),
    "prefix": (4, 2, 1, "potential"), "restart": (4, 4, 2, "potential"),
    "fault": (8, 4, 1, "fault"),
    "lin8": (8, 4, 2, "linear"), "pot8": (8, 4, 2, "potential"),
    "lin16": (16, 8, 1, "linear"), "pot16": (16, 8, 1, "potential"),
}


def payload(rows, rank, active, n):
    samples = [v.split() for v in rows if v.startswith("POTENTIAL ")]
    require(len(samples) == len(active), "potential count")
    result = []
    for step, row in zip(active, samples):
        require(len(row) == 8 and row[:4] == ["POTENTIAL", str(rank), str(step), str(n)],
                "potential clock or mesh")
        owned, kept, incoming, sent = map(int, row[4:])
        require(0 <= owned == kept <= n and 0 <= incoming <= n - owned and sent >= 0,
                "invalid retained sample count")
        result.append((owned, incoming, sent))
    traffic = [v for v in rows if v.startswith("openmhd-halo ")
               and "stage=moving-potential" in v.split()]
    require(len(traffic) == int(bool(active)), "potential transport count")
    if active:
        fields = dict(v.split("=") for v in traffic[0].split()[1:])
        require(fields["stage"] == "moving-potential" and fields["mode"] == "sparse"
                and int(fields["rank"]) == rank and int(fields["calls"]) == len(active)
                and int(fields["payload_bytes"]) == 48 * sum(x[1] for x in result)
                and int(fields["full_bytes"]) == 48 * sum(n - x[0] for x in result),
                "mismatched potential bytes")
    return result


def inspect(case, receipt, folder):
    config = receipt["case"]
    side, size, workers, mode = CASES[case]
    n = side**3
    require(config["source"] == SOURCE and config["runner"] == sha(HERE / "halo_case.py")
            and (config["side"], config["ranks"], config["workers"], config["mode"]) == CASES[case]
            and config["stop"] == ("pending" if case == "prefix" else "end")
            and ("parent" in config) == (case == "restart")
            and len(receipt["ranks"]) == size and 0 < receipt["seconds"] < math.inf,
            "input identity")
    if mode == "fault":
        for i, record in enumerate(receipt["ranks"]):
            require(record["trace"] == [f"POTENTIAL {i} modes field row column retry"],
                    "collective failure or retry")
        return None, dict(rollback_ranks=size)
    ticks = {"prefix": 2, "restart": 14}.get(case, 16)
    offset = 2 if case == "restart" else 0
    mixed = [i for i in range(1, ticks+1) if (i+offset) % 4]
    traces, costs, rows = [], [], []
    for i, record in enumerate(receipt["ranks"]):
        logs = record["diagnostics"]
        for ext, lines in (("txt", record["trace"]), ("log", logs)):
            (folder/f"{case}-{i}.{ext}").write_text("\n".join(lines)+"\n")
        if side == 4:
            trace = gas_trace(folder, case, i), []
        else:
            trace = science(folder, case, i, side)
        require(trace[0][-1][-1] == receipt["checkpoint"] and
                all(re.fullmatch("[0-9a-f]{64}", t[-1]) for t in trace[0]), "checkpoint")
        traces.append(trace)
        cost, = [v.split() for v in logs if v.startswith("COST ")]
        require(len(cost) == 6 and cost[1] == str(i) and 0 < float(cost[2]) < math.inf
                and int(cost[5]) >= 0, "advance or traffic record")
        costs.append((float(cost[2]), int(cost[5])))
        rows.append(payload(logs, i, mixed if mode == "potential" else [], n))
    require(all(t == traces[0] for t in traces), "rank differences")
    largest, received = 0, 0
    for tick in zip(*rows):
        require(sum(x[0] for x in tick) == n and sum(x[1] for x in tick) == sum(x[2] for x in tick),
                "ownership or row balance")
        largest = max(largest, max(x[0]+x[1] for x in tick))
        received += sum(x[1] for x in tick)
    if case == "pot16":
        require(largest < n, "no reduction of peak predicted field storage")
    summary = dict(ticks=ticks, advance_s=max(x[0] for x in costs),
                   received_bytes=sum(x[1] for x in costs), checkpoint=receipt["checkpoint"])
    if mode == "potential":
        summary.update(max_rows=largest, remote_rows=received, potential_bytes=48*received,
                       dense_value_bytes=32*n*(size-1)*len(mixed))
    return traces[0], summary


def verify(inputs):
    require(set(inputs) == set(CASES), "case coverage")
    summary, traces = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for case in CASES:
            traces[case], summary[case] = inspect(case, inputs[case], Path(tmp))
            config = inputs[case]["case"]
            require(re.fullmatch("[0-9a-f]{64}", config["binary"])
                    and (case == "fault" or config["binary"] == inputs["gas"]["case"]["binary"]),
                    "driver identity")
    for mode in ("lin8", "pot8", "lin16", "pot16", "irr"):
        side = CASES[mode][0]
        require(traces[mode] == traces["gas" if side == 4 else f"s{side}"],
                "serial trajectory or divergence mismatch")
    require(inputs["restart"]["case"]["parent"] == inputs["prefix"]["checkpoint"]
            and traces["prefix"][0] + traces["restart"][0] == traces["gas"][0],
            "pending restart or parent trajectory mismatch")
    return summary


def archive():
    return json.loads(gzip.decompress((REFERENCE / "receipts.json.gz").read_bytes()))


if __name__ == "__main__":
    print(json.dumps(verify(archive()), sort_keys=True, indent=2, allow_nan=False))
