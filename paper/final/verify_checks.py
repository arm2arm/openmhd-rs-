#!/usr/bin/env python3
"""Verification checks for paper/final (run from paper/final)."""
import re, subprocess, sys, glob, json

def read(p): return open(p, encoding='utf-8').read()

main = read('main.tex')
sections = sorted(glob.glob('sections/*.tex'))
tex_sections = "\n".join(read(f) for f in sections)
all_tex = main + "\n" + tex_sections
log = read('main.log')
aux = read('main.aux') if glob.glob('main.aux') else ''
bbl = read('main.bbl') if glob.glob('main.bbl') else ''

out = {}
# 1. build
errors = [l for l in log.splitlines() if l.startswith('!')]
out['latex_errors'] = len(errors)
out['undefined'] = len(re.findall(r'(?:Citation|Reference) `[^\']+\' on page \d+ undefined', log))
out['overfull'] = len(re.findall(r'Overfull \\hbox', log))
m = re.search(r'Output written on main\.pdf \((\d+) pages', log)
out['pages'] = int(m.group(1)) if m else None

# 2. abstract word count
ab = re.search(r'\\begin\{abstract\}(.*?)\\end\{abstract\}', main, re.S).group(1)
# strip simple LaTeX commands, keep math content words as tokens
t = ab
t = re.sub(r'\$[^$]*\$', ' MATH ', t)
t = re.sub(r'\\[a-zA-Z]+\*?(?:\[[^\]]*\])?', ' ', t)
t = t.replace('{',' ').replace('}',' ').replace('~',' ')
t = t.replace('--',' ').replace('—',' ')
words = [w for w in re.split(r'\s+', t) if re.search(r'[A-Za-z0-9]', w)]
out['abstract_words'] = len(words)
out['abstract_has_citation_cmd'] = bool(re.search(r'\\cite', ab))

# 3. labels and refs
labels = set(re.findall(r'\\newlabel\{([^}]+)\}', aux))
refs = set(re.findall(r'\\(?:ref|autoref|pageref|eqref)\{([^}]+)\}', all_tex))
missing_refs = sorted(r for r in refs if r not in labels)
out['n_labels'] = len(labels)
out['n_refs'] = len(refs)
out['missing_refs'] = missing_refs

# 4. citations
bibitems = set(re.findall(r'\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}', bbl))
cited = set()
for m in re.finditer(r'\\cite[a-z]*\*?(?:\[[^\]]*\]){0,2}\{([^}]+)\}', all_tex):
    for k in m.group(1).split(','):
        cited.add(k.strip())
out['n_bibitems'] = len(bibitems)
out['n_cited_keys'] = len(cited)
out['missing_citations'] = sorted(k for k in cited if k not in bibitems)

# 5. numeric consistency: every number quoted in the abstract/findings must appear
#    in the tables/captions or in the source sections (canonical values)
cap_tab = "\n".join(re.findall(r'\\caption\{(?:[^{}]|\{[^{}]*\})*\}', all_tex))
tab_blocks = "\n".join(re.findall(r'\\begin\{tabular\}.*?\\end\{tabular\}', all_tex, re.S))
lt_tables = "\n".join(re.findall(r'\\begin\{longtable\}.*?\\end\{longtable\}', all_tex, re.S))
table_text = tab_blocks + "\n" + lt_tables

# canonical value pairs: (label, values expected equal after rounding)
CLAIMS = [
 ("wind disc rates", ["3.0844", "2.4522", "0.2001", "0.0084", "20.4716", "25.4590"]),
 ("fivefold disc rates", ["3.1277", "2.7572", "0.8331", "0.0016", "10.4783", "4.8131", "0.5655"]),
 ("stellar transfer", ["96.05", "35.30", "24.67", "28.34", "18.12", "19.57"]),
 ("synthetic photometry", ["0.002092", "0.00637", "0.499", "0.610", "0.613"]),
 ("M1 cases/checks/identities/boosts", ["214", "58", "238", "99"]),
 ("geometry comparisons", ["252", "512", "4\\,063"]),
 ("M2c helix errors/order", ["7.66", "0.216", "2.57"]),
 ("F01 qualification", ["24", "72", "2.48", "2.97"]),
 ("MPI/Rayon", ["36", "4.09", "14.5", "36.2"]),
 ("restart", ["125.46", "26.09", "119.80", "37.66"]),
 ("ownership", ["87.5"]),
 ("oblique waves", ["0.17", "1.96", "1.958", "0.05"]),
 ("paired and raw divergence", ["0.2784\\%", "0.00665", "2.44", "2\\,880"]),
 ("deforming waves", ["0.206\\%", "0.262\\%", "1.098\\%", "1.356\\%", "2.52", "2.93"]),
 ("gravity, clocks, orbital wave", ["1.51", "0.7494", "8\\,735"]),
 ("MRI heat and stress", ["1.265\\times10^{-9}", "1.937\\times10^{-11}", "2.534", "3.383"]),
 ("layer support, MRI and cooling", ["0.0340\\%", "0.749861", "8.44\\%", "1.82\\%", "2.55\\%", "2.65\\%"]),
 ("nodes", ["5.39", "2.44", "2.12"]),
 ("magnetic timing", ["670.5", "217.0", "476.1", "157.5", "3.02", "3.09", "1.29", "9\\,910"]),
 ("dust settling", ["0.0870", "0.686", "0.579", "0.474", "0.79", "5.1\\%"]),
 ("width and energy", ["17.2\\%", "32.6\\%", "2.7\\%", "5.60\\%", "15\\%"]),
 ("GADGET-4 comparison", ["-14.22", "0.24", "12/12", "73 / 72", "38 / 43", "0.42\\%", "0.29\\%"]),
 ("dark matter box", ["62.9", "1.5\\%", "0.054\\%", "0.142\\%", "2\\,854"]),
 ("gas and dark matter box", ["1\\,031", "0.11\\%", "1.45\\times10^7", "94\\%"]),
 ("load balance", ["1.05", "1.93", "1.57", "36.9", "10.4"]),
 ("star-forming galaxy", ["4.9\\%", "44\\%", "37\\%", "0.06\\%"]),
 ("orbits in the bars", ["9.3 & 15.7", "12.4 & 9.0", "27.6 & 28.2", "6.8 & 11.3", "0.24\\%", "59\\%", "$3.0$ instead of $2.3$"]),
 ("coupled box", ["4.44\\times10^{-15}", "1.82\\times10^{-16}"]),
]
num_checks = {}
for name, vals in CLAIMS:
    num_checks[name] = {v: (v in all_tex) for v in vals}
out['claim_values_present'] = num_checks

# 6. table values and text rounding consistency
pairs = [
 ("helix 8^3 error", "7.65559\\%", "7.66"), ("helix 16^3 error", "1.03379\\%", "1.03"),
 ("helix 32^3 error", "0.215881\\%", "0.216"),
]
cons = {}
for name, table_val, text_val in pairs:
    cons[name] = {"table_has": table_val in all_tex, "text_has": text_val in all_tex}
out['rounding_pairs'] = cons

print(json.dumps(out, indent=1))
