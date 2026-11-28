#!/usr/bin/env python3
"""brand-bridge: how Prizm connects to a brand's own repository. Live: Prizm's brands/BRAND is a link straight into
the brand's folder, so it reads and writes the real files. Saving back to the brand repo goes only through that repo's
own save command, file by file. Deleting, moving and rewriting history there is refused by the machine's guard
(a pre-command check that resolves every path, links included), never by this tool's good manners.

    bridge.py connect BRAND --repo PATH --save "<save command with {msg} and {files}>"   link brands/BRAND, record the bridge
    bridge.py status BRAND                       what is new or changed in the brand folder, by git
    bridge.py save BRAND -m "<what changed>" FILE [FILE ...]   commit just these files through the brand repo's save

Bridges live in ~/.prizm/bridges/BRAND.json (they name repos and paths, so never in this repo). Python 3.9, stdlib.
"""
import argparse, json, os, shlex, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOME = Path(os.path.expanduser(os.environ.get("BRIDGES_HOME") or "~/.prizm/bridges"))


def cfg(brand):
    f = HOME / (brand + ".json")
    if not f.is_file():
        sys.exit("No bridge for %s. Run: bridge.py connect %s --repo <path> --save \"...\"" % (brand, brand))
    c = json.loads(f.read_text())
    c["repo"] = Path(os.path.expanduser(c["repo"]))
    return c


def connect(a):
    HOME.mkdir(parents=True, exist_ok=True)
    repo = Path(os.path.expanduser(a.repo)).resolve()
    folder = a.folder or "brands/" + a.brand
    target = repo / folder
    if not target.is_dir():
        sys.exit("No brand folder at %s" % target)
    link = REPO / "brands" / a.brand
    if link.is_symlink():
        if Path(os.readlink(link)).resolve() != target.resolve():
            sys.exit("brands/%s already links elsewhere: %s" % (a.brand, os.readlink(link)))
    elif link.exists():
        sys.exit("brands/%s is a real folder here; move its work into the brand repo first, then connect." % a.brand)
    else:
        link.symlink_to(target, target_is_directory=True)
    (HOME / (a.brand + ".json")).write_text(json.dumps(
        {"brand": a.brand, "repo": str(repo), "folder": folder, "save": a.save, "mode": "live"}, indent=1) + "\n")
    print("brands/%s → %s (live)" % (a.brand, target))
    return 0


def status(a):
    c = cfg(a.brand)
    r = subprocess.run(["git", "-C", str(c["repo"]), "status", "--porcelain", "--", c["folder"]], capture_output=True, text=True)
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    print("%s: %d new or changed file(s) in the brand folder (anyone's, not only Prizm's)" % (a.brand, len(lines)))
    for l in lines[:30]:
        print("  " + l)
    return 0


def save(a):
    c = cfg(a.brand)
    folder = c["folder"].rstrip("/") + "/"
    rel = []
    for f in a.files:
        p = Path(f)
        full = (REPO / "brands" / a.brand / p) if not p.is_absolute() and not str(p).startswith(folder) else (c["repo"] / p)
        full = full.resolve()
        try:
            r = full.relative_to(c["repo"].resolve())
        except ValueError:
            sys.exit("%s is not inside the brand repo" % f)
        if not str(r).startswith(folder):
            sys.exit("%s is outside the brand folder %s" % (f, folder))
        if not full.is_file():
            sys.exit("%s does not exist (deletions are never saved from here)" % f)
        rel.append(str(r))
    cmd = c["save"].replace("{msg}", shlex.quote(a.m)).replace("{files}", " ".join(shlex.quote(x) for x in rel))
    return subprocess.run(cmd, shell=True, cwd=str(c["repo"])).returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="do", required=True)
    c = sub.add_parser("connect"); c.add_argument("brand"); c.add_argument("--repo", required=True)
    c.add_argument("--folder"); c.add_argument("--save", required=True)
    s = sub.add_parser("status"); s.add_argument("brand")
    v = sub.add_parser("save"); v.add_argument("brand"); v.add_argument("-m", required=True); v.add_argument("files", nargs="+")
    a = ap.parse_args()
    return {"connect": connect, "status": status, "save": save}[a.do](a)


if __name__ == "__main__":
    sys.exit(main())
