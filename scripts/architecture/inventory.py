"""Inventory the product workspaces and their checked-in Rust module trees.

Cargo owns target discovery, including examples, tests and build scripts.
Only targets rooted in src/ are expanded. This source view includes test and
feature-gated declarations without compiling a feature selection or expanding
macros. File modules point to line one, inline modules to their declaration.
"""
import json
from pathlib import Path
import re
import shutil
import subprocess


def _packages(root):
    cargo = shutil.which("cargo") or str(Path.home()/".cargo/bin/cargo")
    packages = {}
    for manifest in ("Cargo.toml", "apps/openmhd-mpi/Cargo.toml"):
        metadata = json.loads(subprocess.check_output(
            [cargo, "metadata", "--format-version", "1", "--no-deps", "--locked",
             "--offline", "--manifest-path", manifest], cwd=root))
        for package in metadata["packages"]:
            name = package["name"]
            if name in packages:
                raise ValueError(f"duplicate workspace package {name}")
            packages[name] = package
    return packages


# Keep Rust strings, comments and char literals opaque, including their braces.
# A lifetime (e.g. 'a) must not consume the next apostrophe as a closing quote.
_TOKEN = re.compile(r"""
    //[^\n]* | /\*
  | \b(?:br|cr|r)(?P<hash>\#*)".*?"(?P=hash)
  | "(?:[^"\\]|\\.)*"
  | '(?:[^'\\\n]|\\(?:x[\da-fA-F]{2}|u\{[^}]*\}|.))'
  | (?P<attrs>(?:\#\[[^\]]+\](?:\s|//[^\n]*\n)*)*)
    \b(?:pub(?:\s*\([^)]*\))?\s+)?(?P<keyword>mod)\s+
    (?P<name>\w+)\s*(?P<end>[;{])
  | (?P<brace>[{}])
""", re.VERBOSE | re.DOTALL)
_COMMENT = re.compile(r"/\*|\*/")
_PATH = re.compile(r'\#\[\s*path\s*=\s*"([^"]+)"\s*\]')
# Covers #[cfg(test)] and #[cfg(all(test, feature = "..."))] in these sources.
_TEST = re.compile(r"\#\[\s*cfg\s*\(\s*(?:all\s*\(\s*)?test\b")


def _tokens(text):
    offset = 0
    while match := _TOKEN.search(text, offset):
        offset = match.end()
        if match[0] == "/*":
            depth = 1
            for mark in _COMMENT.finditer(text, offset):
                depth += 1 if mark[0] == "/*" else -1
                if not depth:
                    offset = mark.end()
                    break
            else:
                raise ValueError("unclosed Rust block comment")
        elif match["brace"] or match["keyword"]:
            yield match


def _child(path, directory, name):
    choices = (directory/(name+".rs"), directory/name/"mod.rs")
    found = [p for p in choices if p.is_file()]
    if len(found) != 1:
        raise ValueError(f"{path}: expected exactly one of {choices}")
    return found[0]


def _modules(root, path, logical, test=False, parents=()):
    if path in parents:
        raise ValueError(f"module cycle at {path}")
    relative = path.relative_to(root).as_posix()
    yield [logical, relative, 1, test]
    text = path.read_text(encoding="utf-8")
    # foo.rs looks for its children in foo/, whereas a target root or mod.rs
    # looks beside itself. A non-inline #[path] is relative to the source file.
    base = path.parent if not parents or path.name == "mod.rs" else path.with_suffix("")
    scopes = [(0, logical, base, test)]
    depth = 0
    for m in _tokens(text):
        if m["brace"]:
            if m["brace"] == "{":
                depth += 1
            else:
                if depth == scopes[-1][0]:
                    scopes.pop()
                depth -= 1
            continue
        level, prefix, directory, inherited = scopes[-1]
        name = m["name"]
        full = prefix+"::"+name
        gated = inherited or bool(_TEST.search(m["attrs"]))
        override = _PATH.search(m["attrs"])
        if m["end"] == "{":
            line = text.count("\n", 0, m.start("keyword"))+1
            yield [full, relative, line, gated]
            depth += 1
            scopes.append((depth, full, directory/(override[1] if override else name), gated))
        else:
            if override:
                child = ((directory if level else path.parent)/override[1]).resolve()
            else:
                child = _child(path, directory, name)
            yield from _modules(root, child, full, gated, (*parents, path))
    if depth or len(scopes) != 1:
        raise ValueError(f"unbalanced Rust scopes in {relative}")


def _coverage(root, result):
    # Check Git's tracked sources, independent of both Cargo and the scanner.
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "crates/*/src/*.rs", "apps/*/src/*.rs"], cwd=root)
    tracked = set(names.decode("utf-8").split("\0")) - {""}
    covered = {row[1] for pkg in result.values() for row in pkg["modules"]}
    missing = tracked-covered
    if missing:
        raise ValueError("unreachable tracked Rust sources: " + ", ".join(sorted(missing)))


def read(root: Path) -> dict:
    """Return records keyed by package, with POSIX paths relative to root."""
    root = root.resolve()
    packages = _packages(root)
    result = {}
    for name, pkg in sorted(packages.items()):
        folder = Path(pkg["manifest_path"]).parent
        deps, dev, external = set(), set(), set()
        for dep in pkg["dependencies"]:
            other, kind = dep["name"], dep["kind"]
            if other in packages and dep.get("path"):
                if kind not in (None, "dev"):
                    raise ValueError(f"unrepresented internal dependency {name} -> {other}: {kind}")
                (dev if kind == "dev" else deps).add(other)
            else:
                external.add(other + ("?" if dep["optional"] else "") + (f" [{kind}]" if kind else ""))
        targets, modules = [], []
        for target in pkg["targets"]:
            src = Path(target["src_path"])
            for kind in target["kind"]:
                targets.append([kind, target["name"], src.relative_to(root).as_posix()])
            if folder/"src" in src.parents:
                modules.extend(_modules(root, src, target["name"]))
        result[name] = dict(dir=folder.relative_to(root).as_posix(), deps=sorted(deps),
                            dev=sorted(dev), external=sorted(external), features=pkg["features"],
                            targets=sorted(targets), modules=sorted(modules))
    _coverage(root, result)
    return result
