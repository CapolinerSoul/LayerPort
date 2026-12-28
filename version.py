"""LayerPort version and release checks. Uses only the Python standard library."""
import argparse
from pathlib import Path
import re

VERSION = "0.4.0"
ROOT = Path(__file__).resolve().parent
HISTORY = ("0.3.0", "0.3.1", "0.3.3")
NUMBER = r"(0|[1-9][0-9]*)"
FORMAT = re.compile(r"\.".join([NUMBER]*3) + r"(?:-(alpha|beta|rc)\.([1-9][0-9]*))?")


def parse(value):
    match = FORMAT.fullmatch(value)
    if not match:
        raise ValueError(f"Invalid LayerPort version {value!r}")
    major, minor, patch, stage, serial = match.groups()
    return (int(major), int(minor), int(patch)), stage, int(serial or 0)


def check_history(entries):
    if tuple(entries[:len(HISTORY)]) != HISTORY:
        raise ValueError("Preserve the original public versions. 0.3.2 was internal.")
    stable, stage, seq = parse(HISTORY[-1])
    target = None
    for name in entries[len(HISTORY):]:
        core, next_stage, n = parse(name)
        major, minor, patch = stable
        if core not in ((major, minor, patch+1), (major, minor+1, 0), (major+1, 0, 0)):
            raise ValueError(f"Expected the next patch, minor or major version after {stable}, got {name}")
        if target and core != target:
            raise ValueError(f"Finish the prerelease series for {target} before {name}")
        if next_stage:
            order = [None, "alpha", "beta", "rc"]
            expected = seq+1 if stage == next_stage else 1
            if order.index(next_stage) < order.index(stage) or n != expected:
                raise ValueError(f"Out-of-order prerelease {name}")
            target = core
        else:
            stable, target = core, None
        stage, seq = next_stage, n


def check(root=ROOT, version=VERSION, tag=None, title=None, prerelease=None):
    _, stage, _ = parse(version)
    def one(path, pattern):
        hits = re.findall(pattern, (root/path).read_text(encoding="utf-8"), re.M)
        if hits != [version]:
            raise ValueError(f"{path} must show {version} exactly once for {pattern}, got {hits}")

    one("README.md", r"^# LayerPort (\S+)$")
    one("docs/index.html", r'<p class="badge">LAYERPORT (\S+) ')
    one("docs/index.html", r"<h2>What changed in ([^<]+)</h2>")
    log = (root/"CHANGELOG.md").read_text(encoding="utf-8")
    entries = re.findall(r"^## \[([^\]]+)\]", log, re.M)
    if entries[:2] != ["Unreleased", version]:
        raise ValueError(f"CHANGELOG.md needs Unreleased followed by [{version}]")
    check_history(entries[1:][::-1])
    if tag is not None and tag != "v"+version:
        raise ValueError(f"Expected tag v{version}, got {tag!r}")
    if title is not None and not re.match(r"^LayerPort " + re.escape(version) + r"(?:$| - .+)", title):
        raise ValueError(f"Expected release title 'LayerPort {version} - description'")
    if prerelease is not None and prerelease != bool(stage):
        raise ValueError("GitHub prerelease flag does not match the version")


def windows_resource():
    core, stage, _ = parse(VERSION)
    numbers = core + (0,)
    if max(core) > 65535:
        raise ValueError("Windows version components must fit in 16 bits")
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=63,
      flags={2 if stage else 0}, OS=0x40004, fileType=1, subtype=0, date=(0,0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('FileDescription','LayerPort'),
    StringStruct('ProductName','LayerPort'),
    StringStruct('FileVersion','{VERSION}'),
    StringStruct('ProductVersion','{VERSION}')])]),
    VarFileInfo([VarStruct('Translation',[1033,1200])])])"""


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--tag")
    cli.add_argument("--title")
    cli.add_argument("--prerelease", choices=["true", "false"])
    args = cli.parse_args()
    flag = None if args.prerelease is None else args.prerelease == "true"
    try:
        check(tag=args.tag, title=args.title, prerelease=flag)
    except ValueError as exc:
        cli.error(str(exc))
    print(f"LayerPort {VERSION} version checks passed.")
