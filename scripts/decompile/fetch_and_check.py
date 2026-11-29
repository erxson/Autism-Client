#!/usr/bin/env python3
"""Check https://autismclient.com/ for a new AUTISM Client JAR release and diff class hashes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

SITE_URL = "https://autismclient.com/"
USER_AGENT = "Autism-Client-Decompile-Sync/1.0"
STATE_PATH = Path(".decompile/state.json")
HASHES_PATH = Path(".decompile/class-hashes.json")
TRACKED_PREFIXES = ("autismclient/", "net/minecraft/", "com/terraformersmc/")


def http_request(url: str, method: str = "GET") -> urllib.request.addinfourl:
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(req, timeout=30)


def find_jar_url(site_url: str) -> str:
    with http_request(site_url) as resp:
        html = resp.read().decode("utf-8", errors="replace")

    # Match href="/download/AUTISM%20Client-5.0-26.2.jar" or similar
    matches = re.findall(r'href=["\']([^"\']*AUTISM(?:%20|\s)Client-[^"\']+\.jar)["\']', html, re.IGNORECASE)
    if not matches:
        raise RuntimeError(f"Could not find AUTISM Client JAR link on {site_url}")
    return urllib.parse.urljoin(site_url, matches[0])


def parse_version_from_url(jar_url: str) -> tuple[str, str]:
    filename = urllib.parse.unquote(Path(urllib.parse.urlparse(jar_url).path).name)
    m = re.match(r"AUTISM Client-(.+?)-([^-]+)\.jar$", filename)
    if m:
        return m.group(1), m.group(2)
    return filename.removesuffix(".jar"), "unknown"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_jar(jar_path: Path) -> tuple[dict, list[str], dict[str, str]]:
    fabric_mod: dict = {}
    bundled_jars: list[str] = []
    class_hashes: dict[str, str] = {}

    with zipfile.ZipFile(jar_path, "r") as zf:
        for info in zf.infolist():
            name = info.filename
            if name == "fabric.mod.json":
                fabric_mod = json.loads(zf.read(name).decode("utf-8"))
            elif name.startswith("META-INF/jars/") and name.endswith(".jar"):
                bundled_jars.append(Path(name).name)
            elif name.endswith(".class") and name.startswith(TRACKED_PREFIXES):
                class_hashes[name] = hashlib.sha256(zf.read(name)).hexdigest()

    return fabric_mod, sorted(bundled_jars), dict(sorted(class_hashes.items()))


def detect_obfuscation(class_hashes: dict[str, str]) -> bool:
    autism_classes = [
        Path(k).stem.split("$", 1)[0]
        for k in class_hashes
        if k.startswith("autismclient/")
    ]
    if not autism_classes:
        return False
    short = sum(1 for c in autism_classes if len(c) <= 2)
    return (short / len(autism_classes)) > 0.30


def write_github_output(values: dict[str, str]) -> None:
    out_file = os.environ.get("GITHUB_OUTPUT")
    if not out_file:
        return
    with open(out_file, "a", encoding="utf-8") as f:
        for k, v in values.items():
            f.write(f"{k}={v}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init", action="store_true", help="Initialize .decompile/state.json and class-hashes.json from current live JAR")
    parser.add_argument("--force", action="store_true", help="Download and prepare report even if ETag/SHA256 matches")
    parser.add_argument("--dry-run", action="store_true", help="Only check site and headers without downloading JAR")
    parser.add_argument("--work-dir", type=Path, default=Path(".decompile/work"), help="Working directory for downloaded JAR and report")
    args = parser.parse_args()

    jar_url = find_jar_url(SITE_URL)
    mod_ver_url, mc_ver_url = parse_version_from_url(jar_url)

    with http_request(jar_url, method="HEAD") as resp:
        etag = resp.headers.get("ETag", "")
        last_modified = resp.headers.get("Last-Modified", "")
        content_length = resp.headers.get("Content-Length", "")

    prev_state: dict = {}
    if STATE_PATH.exists():
        prev_state = json.loads(STATE_PATH.read_text(encoding="utf-8"))

    print(f"Upstream JAR: {jar_url}")
    print(f"ETag: {etag} | Last-Modified: {last_modified} | Size: {content_length}")

    if not args.init and not args.force and prev_state:
        if prev_state.get("jar_url") == jar_url and prev_state.get("etag") == etag and etag:
            print("No upstream update detected (ETag & URL match).")
            write_github_output({"has_update": "false"})
            return 0

    if args.dry_run:
        print("Dry run complete.")
        return 0

    args.work_dir.mkdir(parents=True, exist_ok=True)
    jar_filename = urllib.parse.unquote(Path(urllib.parse.urlparse(jar_url).path).name)
    jar_path = args.work_dir / jar_filename

    print(f"Downloading {jar_url} -> {jar_path} ...")
    with http_request(jar_url) as resp, jar_path.open("wb") as out:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            out.write(chunk)

    jar_sha256 = sha256_file(jar_path)
    if not args.init and not args.force and prev_state.get("sha256") == jar_sha256:
        print("No upstream update detected (SHA-256 matches).")
        write_github_output({"has_update": "false"})
        return 0

    fabric_mod, bundled_jars, new_hashes = inspect_jar(jar_path)
    mod_version = str(fabric_mod.get("version") or mod_ver_url)
    # fabric.mod.json version often looks like "5.0-26.2"
    if "-" in mod_version and mod_ver_url in mod_version:
        clean_mod_ver = mod_version.split("-", 1)[0]
    else:
        clean_mod_ver = mod_ver_url

    depends = fabric_mod.get("depends", {})
    mc_version = str(depends.get("minecraft") or mc_ver_url).lstrip("~>=^")
    obfuscated = detect_obfuscation(new_hashes)

    new_state = {
        "mod_version": clean_mod_ver,
        "mc_version": mc_version,
        "full_version": mod_version,
        "jar_url": jar_url,
        "etag": etag,
        "last_modified": last_modified,
        "sha256": jar_sha256,
    }

    if args.init:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(json.dumps(new_state, indent=2) + "\n", encoding="utf-8")
        HASHES_PATH.write_text(json.dumps(new_hashes, indent=2) + "\n", encoding="utf-8")
        print(f"Initialized {STATE_PATH} and {HASHES_PATH} ({len(new_hashes)} tracked classes).")
        return 0

    prev_hashes: dict[str, str] = {}
    if HASHES_PATH.exists():
        prev_hashes = json.loads(HASHES_PATH.read_text(encoding="utf-8"))

    added = sorted(k for k in new_hashes if k not in prev_hashes)
    modified = sorted(k for k in new_hashes if k in prev_hashes and new_hashes[k] != prev_hashes[k])
    deleted = sorted(k for k in prev_hashes if k not in new_hashes)

    report = {
        "state": new_state,
        "jar_path": str(jar_path),
        "fabric_mod": fabric_mod,
        "bundled_jars": bundled_jars,
        "obfuscated": obfuscated,
        "added": added,
        "modified": modified,
        "deleted": deleted,
        "new_hashes": new_hashes,
    }
    report_path = args.work_dir / "decompile-report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    summary_lines = [
        f"## Upstream Build: `{mod_version}` (`{jar_filename}`)",
        "",
        f"- **URL**: {jar_url}",
        f"- **SHA-256**: `{jar_sha256}`",
        f"- **Minecraft**: `{depends.get('minecraft', 'unknown')}` | **Fabric Loader**: `{depends.get('fabricloader', 'unknown')}` | **Fabric API**: `{depends.get('fabric-api', 'unknown')}`",
        f"- **Obfuscation detected**: `{'YES' if obfuscated else 'no'}`",
        f"- **Class diff**: +{len(added)} added, ~{len(modified)} modified, -{len(deleted)} deleted (out of {len(new_hashes)} tracked classes)",
        "",
        "### Bundled `META-INF/jars/`",
        *(f"- `{j}`" for j in bundled_jars),
    ]
    if added or modified or deleted:
        summary_lines.extend(["", "### Changed Classes (sample, up to 50)"])
        for prefix, items in (("+", added), ("~", modified), ("-", deleted)):
            for item in items[:20]:
                summary_lines.append(f"- `{prefix} {item}`")

    (args.work_dir / "decompile-summary.md").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

    print(f"Update ready: +{len(added)} ~{len(modified)} -{len(deleted)} classes.")
    write_github_output({
        "has_update": "true",
        "mod_version": clean_mod_ver,
        "mc_version": mc_version,
        "full_version": mod_version,
        "jar_path": str(jar_path),
        "report_path": str(report_path),
        "obfuscated": str(obfuscated).lower(),
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
