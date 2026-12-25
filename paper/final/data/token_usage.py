"""Tokens processed for OpenMHD-RS, from the session logs on this machine.

usage: token_usage.py CUTOFF_UTC OUT_FOLDER      e.g. 2026-12-25T00:00:00

Reads usage counters only, never text. Counts every response once, by its identifier.
Writes daily.csv and summary.json with sums only.
"""
import collections, csv, json, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HOME = Path.home()
ORCA = HOME / "Library/Application Support/orca"
START = "2026-11-03"
# Claude Code has deleted its oldest logs. A count on 28 November 2026, 10:05 UTC, still had them:
# responses, cached, uncached and output tokens.
RECORDED = "2026-11-28T10:05:21.261"
RECORD = (1233, 561_388_476, 12_321_127, 1_983_158)


def lines(path):
    if path.suffix == ".zst":
        process = subprocess.Popen(["zstd", "-q", "-dc", str(path)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        yield from process.stdout
        if process.wait():
            raise RuntimeError(f"cannot read {path}")
    else:
        with path.open("rb") as file:
            yield from file


def codex(path):
    """Responses of one Codex session: id -> (time, model, cached, uncached, output, kind)."""
    ours, kind, rows, counted = None, "main", {}, []
    for raw in lines(path):
        if ours is None and b'"session_meta"' in raw[:200]:
            meta = json.loads(raw)["payload"]
            url = str((meta.get("git") or {}).get("repository_url")).lower().removesuffix(".git")
            ours = url.endswith("/openmhd-rs-") or "openmhd-rs-" in Path(meta.get("cwd", "")).parts
            source = json.dumps(meta.get("source")) + str(meta.get("thread_source"))
            kind = "review" if "guardian" in source or "review" in source else "worker" if "subagent" in source else "main"
            if not ours:
                return path, None, {}, 0
        head = raw[:200]
        if b'"token_usage_record"' in head:
            record = json.loads(raw)
            p = record["payload"]
            u = p["usage"]
            rows[p["response_id"]] = (record["timestamp"], str(p.get("model")), u["cached_input_tokens"], u["input_tokens"] - u["cached_input_tokens"], u["output_tokens"], kind)
        elif b'"token_count"' in head:
            info = json.loads(raw)["payload"].get("info")
            if info:
                counted.append(info["total_token_usage"]["total_tokens"])
    return path, ours, rows, max(counted, default=0)


def claude():
    """Responses of Claude Code: id -> [time, model, cached, uncached, output, kind]."""
    rows, files = {}, set()
    for root in [HOME / ".claude/projects", *ORCA.glob("claude-profiles/*/home/projects")]:
        for path in root.glob("*openmhd-rs-*/**/*.jsonl"):
            if path.resolve() in files:
                continue
            files.add(path.resolve())
            for raw in lines(path):
                if b'"usage"' not in raw:
                    continue
                try:
                    record = json.loads(raw)
                except ValueError:
                    continue
                m = record.get("message")
                if record.get("type") != "assistant" or not isinstance(m, dict) or not m.get("usage") or not m.get("id") or m.get("model") == "<synthetic>":
                    continue
                u = m["usage"]
                values = (u.get("cache_read_input_tokens") or 0, (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0), u.get("output_tokens") or 0)
                kind = "worker" if record.get("isSidechain") else "main"
                old = rows.get(m["id"])
                if old:
                    values = tuple(map(max, values, old[2:5]))
                    rows[m["id"]] = (min(old[0], record["timestamp"]), old[1], *values, old[5])
                else:
                    rows[m["id"]] = (record["timestamp"], m["model"], *values, kind)
    return rows, len(files)


def main(cutoff, folder):
    roots = [HOME / ".codex", ORCA / "codex-runtime-home/home", *ORCA.glob("codex-accounts/*/home")]
    paths = {p.resolve() for r in roots for k in ("sessions", "archived_sessions") for p in (r / k).rglob("rollout-*") if p.suffix in (".jsonl", ".zst")}
    responses, sessions, gaps = {}, 0, 0
    with ProcessPoolExecutor(8) as pool:
        for path, ours, rows, counted in pool.map(codex, sorted(paths), chunksize=4):
            if ours:
                sessions += bool(rows)
                gaps += not rows and counted > 0
                for key, row in rows.items():
                    responses.setdefault(key, row)
    ours, files = claude()
    tables = {"Codex": responses, "Claude": ours}
    daily, total, models, kinds = (collections.defaultdict(lambda: [0] * 4) for _ in range(4))
    for agent, table in tables.items():
        for when, model, *values, kind in table.values():
            if not START <= when < cutoff:
                continue
            for key, place in (((when[:10], agent), daily), (agent, total), ((agent, model), models), ((agent, kind), kinds)):
                for i, v in enumerate((1, *values)):
                    place[key][i] += v
    kept = [row[2:5] for row in ours.values() if row[0] < RECORDED]
    lost = [RECORD[0] - len(kept), *(r - sum(k[i] for k in kept) for i, r in enumerate(RECORD[1:]))]
    if min(lost) < 0 or cutoff < RECORDED:
        lost = [0] * 4
    if any(lost):
        for place in (total["Claude"], models["Claude", "deleted logs"], daily[START + "/2026-11-28", "Claude, deleted logs"]):
            for i, v in enumerate(lost):
                place[i] += v
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "daily.csv").open("w", newline="") as file:
        out = csv.writer(file, lineterminator="\n")
        out.writerow("date_utc,agent,responses,cached_input,uncached_input,output,total_tokens".split(","))
        for (day, agent), v in sorted(daily.items()):
            out.writerow([day, agent, *v, sum(v[1:])])
    show = lambda d: {" / ".join(k) if isinstance(k, tuple) else k: dict(zip(("responses", "cached", "uncached", "output", "total"), (*v, sum(v[1:])))) for k, v in sorted(d.items())}
    result = dict(cutoff=cutoff, codex_sessions=sessions, codex_sessions_without_records=gaps, claude_files=files, total=show(total), models=show(models), kinds=show(kinds))
    (folder / "summary.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
