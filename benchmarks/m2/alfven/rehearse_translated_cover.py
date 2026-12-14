"""Rebuild two submitted B01 stages and test the cover change without submitting work."""
import argparse
from pathlib import Path

from adopt_translated_cover import MODULE, NEW, OLD, lineage
from advance_b01_slurm import prepare
from slurm_b01_window import read, write
from translated_cover import WAVES, file_pin, require


def rehearse(archive, released, wave, proof, output):
    output.mkdir()
    prior = archive / wave / "window36"
    actual = released / wave / "window37"
    unchanged = {}
    for previous, original in ((archive / wave / "window35", prior), (prior, actual)):
        stage = output / original.name
        decision = prepare(previous, wave, stage)
        require(decision["passed"] and not decision["complete"]
                and file_pin(stage / "prepared.json") == file_pin(original / "prepared.json")
                == read(original / "submissions.json")["plan"], "identical original " + original.name)
        unchanged[original.name] = file_pin(stage / "prepared.json")
    changed = output / "translated"
    decision = prepare(prior, wave, changed, translated_cover_proof=proof)
    require(decision.pop("translated_cover") == lineage(37)
            and decision == read(actual / "parent-window.json"), "identical window-36 decision")
    cases = {}
    for boost in range(3):
        label = f"{wave}-{boost}"
        old = actual / "cases" / label
        new = changed / "cases" / label
        before = read(old / "inputs/review-plan.json")
        after = read(new / "inputs/review-plan.json")
        require(after.pop("translated_cover") == lineage(37)
                and after["readers"].pop(MODULE) == NEW and before["readers"].pop(MODULE) == OLD
                and before == after, "same remaining plan " + label)
        files = set((old / "inputs.sha256").read_text().splitlines())
        changes = set((new / "inputs.sha256").read_text().splitlines()) ^ files
        allowed = {"inputs/" + name for name in (MODULE, "review-plan.json", "preflight.json")}
        require(len(changes) == 6 and {line.split("  ", 1)[1] for line in changes} == allowed
                and read(new / "inputs/preflight.json")["native_executed"] is False,
                "only reader, plan and preflight receipt may change " + label)
        cases[label] = file_pin(new / "inputs.sha256")
    write(output / "comparison.json", dict(wave=wave, original=unchanged, translated=cases,
                                          native_executed=False, passed=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path, help="directory with the submitted windows 35 and 36")
    cli.add_argument("released", type=Path, help="directory with the submitted window 37")
    cli.add_argument("wave", choices=WAVES)
    cli.add_argument("proof", type=Path)
    cli.add_argument("output", type=Path)
    rehearse(**vars(cli.parse_args()))
