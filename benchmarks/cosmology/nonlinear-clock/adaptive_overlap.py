"""Read-only halo migration and overlap diagnostics registered in ADAPTIVE_OVERLAP.md."""

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import BadZipFile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def direction(links, sizes, leaders, other_sizes, other_leaders, bucket, cutoff):
    """Describe the largest overlap and all opposite groups dominated by this one."""
    result = {}
    for group, parts in links.items():
        n = sizes[group]
        parts.sort(key=lambda item: (-item[1], other_leaders[item[0]]))
        best, shared = parts[0]
        m = other_sizes[best]
        require(sum(size for _, size in parts) == n, "incomplete group overlap")
        dominated = [dict(leader=other_leaders[k], size=other_sizes[k], shared=v)
                     for k, v in parts if other_sizes[k] >= cutoff and 2*v > other_sizes[k]]
        result[group] = dict(
            leader=leaders[group], size=n, bin=bucket(n),
            best_leader=other_leaders[best], best_size=m, best_bin=bucket(m),
            shared=shared, fraction=shared/n, fraction_of_best=shared/m,
            jaccard=shared/(n + m - shared), ties=sum(v == shared for _, v in parts),
            second_shared=parts[1][1] if len(parts) > 1 else 0,
            underflow_particles=sum(v for k, v in parts if other_sizes[k] < cutoff),
            dominated=dominated, reciprocal=False)
    return result


def overlap(ids, candidate, reference, edges):
    """Inputs are in increasing immutable ID order. FoF label numbers are local."""
    require(len(ids) == len(candidate) == len(reference) > 0
            and all(type(i) is int and 0 <= i < 2**64 for i in ids)
            and all(a < b for a, b in zip(ids, ids[1:])), "invalid common ID inventory")
    require(len(edges) >= 2 and all(type(i) is int and i > 0 for i in edges)
            and all(a < b for a, b in zip(edges, edges[1:])), "invalid bin edges")
    cutoff = edges[0]
    bins = [str(edge) for edge in edges[:-1]]
    retained = bins + ["overflow"]
    classes = ["underflow"] + retained

    def bucket(n):
        if n < cutoff:
            return "underflow"
        if n > edges[-1]:
            return "overflow"
        # numpy.histogram includes the right endpoint of the final bin.
        return bins[min(len(bins)-1, bisect_right(edges, n)-1)]

    def inventory(labels):
        leaders = {}
        for i, group in zip(ids, labels):
            require(type(group) is int and 0 <= group < len(ids), "invalid group label")
            leaders.setdefault(group, i)
        return Counter(labels), leaders

    def matrix():
        return {key: dict.fromkeys(classes, 0) for key in classes}

    def choose2(n):
        return n*(n-1)//2

    rs, rl = inventory(reference)
    cs, cl = inventory(candidate)
    rparts, cparts = defaultdict(list), defaultdict(list)
    flow, mutual = matrix(), matrix()
    common = 0
    for (r, c), count in Counter(zip(reference, candidate)).items():
        flow[bucket(rs[r])][bucket(cs[c])] += count
        if rs[r] >= cutoff:
            rparts[r].append((c, count))
        if cs[c] >= cutoff:
            cparts[c].append((r, count))
        if min(rs[r], cs[c]) >= cutoff:
            common += choose2(count)
    require(sum(sum(row.values()) for row in flow.values()) == len(ids), "particle flow")
    refs = direction(rparts, rs, rl, cs, cl, bucket, cutoff)
    cands = direction(cparts, cs, cl, rs, rl, bucket, cutoff)
    for r, row in refs.items():
        c = rparts[r][0][0]
        if c in cands and cparts[c][0][0] == r:
            row["reciprocal"] = cands[c]["reciprocal"] = True
            mutual[row["bin"]][cands[c]["bin"]] += 1

    def describe(groups):
        rows = sorted(groups.values(), key=lambda row: row["leader"])
        best = matrix()
        for row in rows:
            best[row["bin"]][row["best_bin"]] += 1
        return dict(groups=rows, best=best, ties=sum(row["ties"] > 1 for row in rows))

    def counts(groups, key):
        selected = [row for row in groups.values() if row["bin"] == key]
        return len(selected), sum(not row["reciprocal"] for row in selected)

    balance = {}
    for key in retained:
        r, unpaired_r = counts(refs, key)
        c, unpaired_c = counts(cands, key)
        outgoing = sum(mutual[key][k] for k in retained if k != key)
        incoming = sum(mutual[k][key] for k in retained if k != key)
        stationary = mutual[key][key]
        require(c == stationary + incoming + unpaired_c and r == stationary + outgoing + unpaired_r
                and c-r == incoming - outgoing + unpaired_c - unpaired_r, "bin migration balance")
        balance[key] = dict(candidate=c, reference=r, difference=c-r, stationary=stationary,
                            incoming=incoming, outgoing=outgoing,
                            unpaired_candidate=unpaired_c, unpaired_reference=unpaired_r)

    cp, rp = (sum(choose2(n) for n in sizes.values() if n >= cutoff) for sizes in (cs, rs))
    entered = sum(flow["underflow"][k] for k in retained)
    left = sum(flow[k]["underflow"] for k in retained)
    total = sum(row["size"] for row in cands.values())
    require(total == sum(row["size"] for row in refs.values()) + entered - left
            and 0 <= common <= min(cp, rp), "membership balance")
    membership = dict(counts=[balance[k]["candidate"] for k in bins],
                      particles=total, entered=entered, left=left, same_group_pairs=cp,
                      reference_pairs=rp, common_pairs=common, added_pairs=cp-common, lost_pairs=rp-common)
    return dict(particle_flow=flow, reciprocal=mutual, balance=balance, membership=membership,
                reference=describe(refs), candidate=describe(cands),
                split_leaders=sorted(g["leader"] for g in refs.values() if len(g["dominated"]) >= 2),
                merger_leaders=sorted(g["leader"] for g in cands.values() if len(g["dominated"]) >= 2))


def verify_pair(result, prior, haloes):
    require(result["membership"] == prior["membership"], "changed membership diagnostics")
    require(haloes == prior["haloes"], "changed registered bin decisions")
    for key, row in haloes.items():
        require(all(result["balance"][key][k] == row[k] for k in ("candidate", "reference")),
                f"changed counts for bin {key}")


def partition(root, folder, case, plan, report, expected, workflows, previous):
    """Verify final labels from the native FoF partition, without regenerating caches."""
    import numpy as np
    from adaptive_comparison import pin, snapshot_pin
    from replay_gravity_time_bins import read_particles
    from review_matched_box import particles_for_epoch
    from structure import PROTOCOL, fof_labels

    ids, masses = expected
    box = plan["box_length_mpc_over_h"]
    if case == "gadget-force":
        x, receipt = particles_for_epoch(folder, case, plan, 3, expected)
        require(receipt == report["receipts"][case], "changed GADGET reference receipt")
        digest, workflow = receipt["raw"]["sha256"], receipt["uuid"]
        receipt_hash = report["input"]["inputs"][case + ".json"]
    else:
        workflow, record = workflows[case]
        raw = (root/case/"receipt.json").read_bytes()
        require(json.loads(raw) == record, f"changed {case} receipt")
        receipt_hash = pin(raw)["sha256"]
        path = root/case/"particles-0003.csv"
        digest = snapshot_pin(record, case, 3, path.read_bytes())
        data = read_particles(path, dict(particles=len(ids), length_mpc_over_h=box), 1.0)
        require(np.array_equal(ids, data["id"]) and np.array_equal(masses, data["mass"]),
                f"changed {case} immutable ID or mass catalogue")
        x = np.column_stack([data[a] for a in "xyz"])
    identity = dict(case=case, epoch=3, snapshot=digest, receipt=receipt_hash, protocol=PROTOCOL)
    require(identity == {k: v for k, v in previous.items() if k != "catalogue"},
            f"changed {case} comparison identity")
    body = (root/"comparison-cache"/f"{case}-3.npz").read_bytes()
    with np.load(BytesIO(body), allow_pickle=False) as cache:
        require(json.loads(str(cache["identity"])) == identity, f"stale {case} cache")
        labels = cache["labels"]
    require(labels.shape == (len(ids),) and labels.dtype.kind == "i"
            and np.array_equal(labels, fof_labels(x, masses, ids, box,
                                                 plan["haloes"]["linking_length_over_spacing"])),
            f"changed {case} FoF labels")
    return labels, dict(identity, workflow=workflow, cache=pin(body))


def review(root, matched):
    import adaptive_comparison as original
    from adaptive_packets import STORE, receipts
    from structure import PROTOCOL

    raw = (root/"results.json").read_bytes()
    require(raw == (STORE/"full"/"results.json").read_bytes(), "changed full comparison")
    baseline = json.loads(raw)
    plan, reports, source = original.archive()
    edges = plan["haloes"]["count_edges"]
    decisions = original.summarize(baseline["epochs"])
    require(baseline["schema"] == "openmhd-c1-adaptive-comparison-v1"
            and baseline["source"] == source and PROTOCOL == source["protocol"]["sha256"]
            and baseline["mode_edges"] == plan["power"]["mode_edges"]
            and baseline["halo_edges"] == edges and edges[0] == 64
            and plan["haloes"]["linking_length_over_spacing"] == 0.2
            and plan["haloes"]["comparison_scale_factor"] == 1
            and all(baseline[k] == value for k, value in decisions.items()),
            "wrong source, policy or adaptive summary")
    for epoch, report in zip(baseline["epochs"], reports):
        for name, row in epoch["archived_controls"].items():
            bins = report["halo_tests"][name] if name == "gadget_time" and epoch["scale_factor"] == 1 else None
            require(row["power"] == list(map(original.signed, report["powers"][name]))
                    and row["haloes"] == bins, f"changed internal control {name}")

    final = baseline["epochs"][-1]
    folder, report = matched/"3", reports[-1]
    expected = original.common(folder, 3, plan, report)
    workflows = receipts(False)
    labels, inputs, catalogues = {}, {}, {}
    for case in original.CASES:
        previous = final["snapshots"][case]
        groups, inputs[case] = partition(root, folder, case, plan, report, expected, workflows, previous)
        archived = report["haloes"][case] if case == "gadget-force" else None
        cat = original.catalogue(groups, *expected, plan, archived)
        require(cat == previous["catalogue"], f"changed {case} catalogue")
        labels[case], catalogues[case] = groups.tolist(), cat

    ids, pairs = expected[0].tolist(), {}
    for name, (candidate, reference, policy) in original.PAIRS.items():
        prior = final["pairs"][name]
        result = overlap(ids, labels[candidate], labels[reference], edges)
        haloes = original.compare_halo_bins(catalogues[candidate], catalogues[reference], plan)
        verify_pair(result, prior, haloes)
        pairs[name] = dict(candidate_name=candidate, reference_name=reference, policy=policy,
                           original_haloes=haloes, **result)
    return dict(schema="openmhd-c1-adaptive-overlap-v1", scale_factor=1.0, particles=len(ids),
                halo_edges=edges, source=source, comparison=original.pin(raw), original=decisions,
                inputs=inputs, pairs=pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("matched", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.root, args.matched), sort_keys=True, indent=2, allow_nan=False))
    except (OSError, EOFError, ValueError, KeyError, TypeError, IndexError, BadZipFile) as exc:
        parser.error(str(exc))
