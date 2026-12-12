"""Build the compact page dataset and inject it into the HTML template.

Usage: python3 build_page.py data.json template.html out.html [--standalone]
--standalone wraps the page in a full HTML document for opening from disk.
"""
import datetime as dt
import json
import sys

from viz_common import CODE_ORDER, EVENTS, TZ, code_series, layout, load, time_range

data = load(sys.argv[1])
tpl = open(sys.argv[2], encoding="utf-8").read()
pos, sectors, S, smax = layout(data)
T0 = dt.datetime(2026, 11, 3, 0, tzinfo=TZ)


def mins(epoch):
    return (epoch - T0.timestamp()) / 60


series = sorted(data["series"], key=lambda s: s["t"])
works = []
for w in data["works"]:
    f = data["final"][w["id"]]
    works.append(dict(
        id=w["id"], kind=w["kind"], area=w["area"], label=w["label"], authors=w["authors"], year=w["year"],
        title=w["title"], venue=w["venue"], url=w["url"], role=w["role"], first=data["first_seen"].get(w["id"]),
        S=f["strength"], n=f["n_files"], bt=f["by_type"], ba=f["by_area"], files=f["files"][:12],
        a=round(pos[w["id"]]["a"], 5), r=round(pos[w["id"]]["r"], 4),
        str=[s["strength"].get(w["id"], 0) for s in series],
    ))
page = dict(
    public=data["public"], unlinked=data["unlinked"], replay=data["recon_check"],
    snapshot=data["snapshot"], snapshotTime=data["snapshot_time"], nCommits=data["n_commits_main"],
    nAuthored=data["n_nonmerge"], nMerges=data["n_merges"], t0=T0.isoformat(), smax=smax,
    areas=[dict(id=a, name=n, n=(sectors[a]["n"] if a in sectors else 1),
                a0=round(sectors[a]["a0"], 5) if a in sectors else None,
                a1=round(sectors[a]["a1"], 5) if a in sectors else None,
                mid=round(sectors[a]["mid"], 5) if a in sectors else None) for a, n in data["areas"]],
    codeOrder=CODE_ORDER, steps=[s["t"] for s in series], loc=[[code_series(s)[c] for c in CODE_ORDER] for s in series],
    works=works, commits=sorted(mins(c["at"]) for c in data["commits"] + data["merges"]),
    components=[dict(g=c["group"], name=c["name"], status=c["status"], milestone=c.get("milestone"), times=[mins(t) for t in c["times"]],
                     cited=[[w, n] for w, n in c["cited"][:8]]) for c in data["components"]],
    events=[[e["t"], e["kind"], e["label"], e.get("key")] for e in EVENTS], weights=data["weights"],
    x0=time_range(data)[0].isoformat(), x1=time_range(data)[1].isoformat(),
)
blob = json.dumps(page, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
out = tpl.replace("__KG_DATA__", blob).replace("__SNAP_DATE__", dt.datetime.fromisoformat(data["snapshot_time"]).strftime("%-d %B %Y"))
if "--standalone" in sys.argv[4:]:
    out = ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
           "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">\n"
           "<style>body{margin:0}[hidden]{display:none!important}</style>\n" +
           out.replace('<div class="wrap">', '</head>\n<body>\n<div class="wrap">', 1) + "\n</body>\n</html>\n")
open(sys.argv[3], "w", encoding="utf-8").write(out)
print("data bytes", len(blob.encode()), "page bytes", len(out.encode()))
