"""Run in the private pilot data folder, with a clean serial export as argument."""
from pathlib import Path
import hashlib
import json
import shutil
import struct
import sys

HERE = Path(__file__).resolve().parent
THIN = HERE.parents[1]
ROOT = Path(sys.argv[1]) / "crates/galaxy-sim"
RUN = Path("segment130")
ORIGINAL = Path("local32")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verify():
    e, = (r for r in json.loads((THIN / "local-trace.json").read_text())["epochs"] if r["step"] == 130)
    assert e["a"] == 0.125
    for name in ("a-0.1250.bin", "a-0.1250.field", "b-0.1250.bin"):
        assert sha(ORIGINAL / name) == e["sha256"][name]
    assert sha(Path("particles.csv")) == "47bf5ff4615bc96c91deba8f7d54ba794fc0b49187660829ed0c3f8a43969aca"
    assert (ORIGINAL / "motion.txt").read_text().strip() == "gas-magnetic"
    assert sha(ORIGINAL / "history.tsv") == sha(THIN / "history-32.tsv") == "cd9f2fb810f9b44f627e4610db70794b9edfaee77a71e2760e8f84ff7f351289"
    data = (ORIGINAL / "a-0.1250.bin").read_bytes()
    field = (ORIGINAL / "a-0.1250.field").read_bytes()
    assert struct.unpack_from("<3d", data) == (0.125, 130, 0)
    assert struct.unpack_from("<2d", data, 32) == (32768, 32768)
    assert field[:8] == b"carryA07" and field[8:40] == hashlib.sha256(data).digest()
    assert field[-32:] == hashlib.sha256(field[:-32]).digest()
    assert struct.unpack_from("<4d", field, 80) == (1, 1, 1, 1)
    assert struct.unpack_from("<Q", field, 144) == (32768,)
    for name, saved in [("restart.bin", data), ("restart.field", field),
                        ("motion.txt", (ORIGINAL / "motion.txt").read_bytes())]:
        assert (RUN / name).read_bytes() == saved
    print("Verified input, motion, binding, guards, 8168 reference and fresh copies.")


def insert(name, anchor, code):
    path = ROOT / name
    original = path.read_text()
    assert original.count(anchor) == 1
    updated = original.replace(anchor, code + anchor)
    assert updated.replace(code, "", 1) == original
    path.write_text(updated)


def stage():
    RUN.mkdir()
    for source, dest in [("a-0.1250.bin", "restart.bin"), ("a-0.1250.field", "restart.field"),
                         ("motion.txt", "motion.txt")]:
        shutil.copyfile(ORIGINAL / source, RUN / dest)
    verify()
    shutil.copyfile(HERE / "observer.rs", ROOT / "src/magnetic/carried/observer.rs")
    insert("src/magnetic/carried.rs", "mod damp;", "pub(crate) mod observer;\n")
    insert("src/cosmic.rs", "        // 1/√a is linear in s while matter dominates.", """
        assert!((130..140).contains(&self.steps));
        if self.steps == 130 {
            assert_eq!(self.a, 0.125);
            crate::magnetic::carried::observer::begin(&self.gas, self.carried.as_ref().unwrap());
        }
""")
    insert("src/cosmic.rs", "                    field.gain(gas, &fits, ratio);", """
                    crate::magnetic::carried::observer::accepted(
                        self.steps + 1, scale_at(after), ds, ratio, &before, gas, field, &fits,
                    );
""")
    insert("examples/cosmic-box.rs", "    let mut row = universe.a * WEIGHED;", """
    assert!(resumed && local_curl && kind == "gas-magnetic" && side == 32);
    assert!(gravity == GravityClock::Shared);
    assert_eq!(universe.steps, 130);
    assert_eq!(universe.a, 0.125);
    assert_eq!(seed, Some(1e-14));
    let b0 = universe.carried().unwrap().mean[2];
    assert!((b0 / (universe.a.sqrt() * 1e-14 * gauss()) - 1.).abs() < 1e-12);
    assert_eq!(SORTED, 64);
    assert!(stops.is_empty() && sources.is_none());
""")
    insert("examples/cosmic-box.rs", "            match gravity {", """
            assert_eq!(boundary, 1.0 / 6.0);
            assert!((130..140).contains(&universe.steps));
""")
    insert("examples/cosmic-box.rs", "            if universe.a >= row || universe.a >= boundary {", """
            if universe.steps == 140 {
                collectively(write(&mut universe))?;
                println!("END 140");
                return Ok(());
            }
""")
    for f in ("src/cosmic.rs", "src/magnetic/carried.rs", "src/magnetic/carried/damp.rs",
              "src/magnetic/carried/observer.rs", "examples/cosmic-box.rs"):
        print(sha(ROOT / f), f)


if sys.argv[2:] == ["verify"]:
    verify()
    assert not (RUN / "history.tsv").exists()
else:
    stage()
