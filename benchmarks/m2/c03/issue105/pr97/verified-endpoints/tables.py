"""Print the two result tables of this page from the committed reviews."""

import json

def small(value):
    digits, power = f"{value:.2e}".split("e")
    return f"{digits}e−{abs(int(power))}"


def load(name):
    with open(name, encoding="utf-8") as file:
        return json.load(file)


runs = load("summary.json")
reviews = [load(f"{run['job']}-review.json") for run in runs]
for run in runs:
    seconds = round(load(f"{run['job']}-resources.json")["wall_seconds"])
    stages, end = run["physical"]["stages"], run["physical"]["endpoint"]
    name = {"weight-one": "Pressure weight one", "gas-van-leer": "Gas-only van Leer"}[run["variant"]]
    print(
        f"| {run['job']} | {name} | {stages['count'] // 2:,} "
        f"| {seconds // 3600} h {seconds // 60 % 60} min {seconds % 60} s | {stages['minimum_pressure']:.8f} "
        f"| {small(stages['maximum_budget_error'])} | {end['dimensionless_divergence_rms']['face_limited']:.5f} |"
    )

first, second = (review["candidate"]["frozen"] for review in reviews)
for name, one in first.items():
    two, limit = second[name], one["limit"]
    if (two["limit"], two["original"]) != (limit, one["original"]):
        raise SystemExit(f"{name}: the two reviews used different limits")
    cells = [f"{value:.10g} {'pass' if value <= limit else 'fail'}" for value in (one["original"], one["error"], two["error"])]
    print(f"| `{name}` | {limit:.10g} | " + " | ".join(cells) + " |")
