"""Check catalogue metadata against the arXiv API (optional, needs network).

Usage: python3 check_arxiv.py [OUT.json]
Writes the arXiv records (title, authors, first-version date, journal reference,
DOI) for every catalogue work with an arXiv link and prints works whose catalogue
title differs from the arXiv title, so they can be checked by hand.
"""
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog  # noqa: E402

NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
ids = {}
for w in catalog.W:
    m = re.search(r"arxiv\.org/abs/(.+)$", w["url"] or "")
    if m:
        ids[m.group(1)] = w
records = {}
keys = sorted(ids)
for i in range(0, len(keys), 12):
    batch = ",".join(keys[i:i + 12])
    url = f"https://export.arxiv.org/api/query?id_list={batch}&max_results=20"
    req = urllib.request.Request(url, headers={"User-Agent": "openmhd-rs-knowledge-graph/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        root = ET.fromstring(resp.read())
    for e in root.findall("a:entry", NS):
        aid = re.sub(r"v\d+$", "", re.sub(r"^https?://arxiv\.org/abs/", "", e.find("a:id", NS).text.strip()))
        jr, doi = e.find("x:journal_ref", NS), e.find("x:doi", NS)
        records[aid] = dict(title=" ".join(e.find("a:title", NS).text.split()),
                            authors=[a.find("a:name", NS).text.strip() for a in e.findall("a:author", NS)],
                            published=e.find("a:published", NS).text[:10],
                            journal_ref=jr.text.strip() if jr is not None else None,
                            doi=doi.text.strip() if doi is not None else None)
    time.sleep(3)  # arXiv API etiquette


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


for aid, w in ids.items():
    r = records.get(aid)
    if r is None:
        print(f"missing from arXiv response: {aid} ({w['label']})")
    elif norm(r["title"])[:40] != norm(w["title"])[:40]:
        print(f"title differs for {aid} ({w['label']}):\n  catalogue: {w['title']}\n  arXiv:     {r['title']}")
if len(sys.argv) > 1:
    with open(sys.argv[1], "w") as fh:
        json.dump(records, fh, indent=1, ensure_ascii=False)
print(f"checked {len(records)} of {len(ids)} arXiv works")
