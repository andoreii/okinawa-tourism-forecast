import io
import json
import subprocess
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "comment_baseline.json"
HASH_FILES = {".yml", ".yaml", ".toml"}
HASH_NAMES = {".env.example"}


def py_comments(src):
    out = []
    lines = src.splitlines()
    for t in tokenize.generate_tokens(io.StringIO(src + "\n").readline):
        if t.type == tokenize.COMMENT:
            row = t.start[0]
            full = lines[row - 1].strip().startswith("#")
            out.append((row, t.string, full))
    return out


def comments(path):
    p = ROOT / path
    if p.suffix == ".py":
        return py_comments(p.read_text())
    if p.suffix == ".ipynb":
        out = []
        for i, cell in enumerate(json.loads(p.read_text())["cells"]):
            if cell["cell_type"] == "code":
                out += [(f"cell{i}:{r}", s, f) for r, s, f in py_comments("".join(cell["source"]))]
        return out
    if p.suffix == ".sql":
        return [(i, l.strip(), l.strip().startswith("--"))
                for i, l in enumerate(p.read_text().splitlines(), 1) if "--" in l]
    if p.suffix in HASH_FILES or p.name in HASH_NAMES:
        return [(i, l.strip(), l.strip().startswith("#"))
                for i, l in enumerate(p.read_text().splitlines(), 1)
                if l.strip().startswith("#") or " # " in l]
    return []


def tracked():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    return [f for f in files if (ROOT / f).exists()]


def counts():
    return {f: n for f in tracked() if (n := len(comments(f)))}


def main(args):
    baseline = json.loads(BASELINE.read_text()) if BASELINE.exists() else {}
    now = counts()

    if "--list" in args:
        for f in sorted(now):
            for row, text, full in comments(f):
                print(f"{f}:{row}: {'full' if full else 'inline'}: {text}")
        print("total", sum(now.values()))
        return 0

    if "--update" in args:
        grew = {f: (baseline.get(f, 0), n) for f, n in now.items() if n > baseline.get(f, 0)}
        if grew and BASELINE.exists():
            print("refusing to raise the baseline:", grew)
            return 1
        BASELINE.write_text(json.dumps(dict(sorted(now.items())), indent=2) + "\n")
        print("baseline now", sum(now.values()), "comments")
        return 0

    bad = 0
    for f in sorted(set(now) | set(baseline)):
        n, allowed = now.get(f, 0), baseline.get(f, 0)
        if n > allowed:
            print(f"{f}: {n} comments, baseline allows {allowed}. remove them (see docs/adr for where decisions go)")
            bad = 1
        elif n < allowed:
            print(f"{f}: {n} comments, baseline still says {allowed}. run: uv run python scripts/comment_ratchet.py --update")
            bad = 1
    if not bad:
        print("comment ratchet ok,", sum(now.values()), "comments left")
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
