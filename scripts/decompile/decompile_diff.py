#!/usr/bin/env python3
"""Incrementally decompile changed classes from an AUTISM Client JAR using Vineflower."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

VINEFLOWER_VERSION = "1.12.0"
VINEFLOWER_URL = f"https://repo1.maven.org/maven2/org/vineflower/vineflower/{VINEFLOWER_VERSION}/vineflower-{VINEFLOWER_VERSION}.jar"
STATE_PATH = Path(".decompile/state.json")
HASHES_PATH = Path(".decompile/class-hashes.json")
LIBS_TOML_PATH = Path("gradle/libs.versions.toml")
SRC_JAVA_DIR = Path("src/main/java")


def ensure_vineflower(cache_dir: Path) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    vf_jar = cache_dir / f"vineflower-{VINEFLOWER_VERSION}.jar"
    if vf_jar.exists():
        return vf_jar
    print(f"Downloading Vineflower {VINEFLOWER_VERSION} from {VINEFLOWER_URL} ...")
    req = urllib.request.Request(VINEFLOWER_URL, headers={"User-Agent": "Autism-Client-Decompile-Sync/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp, vf_jar.open("wb") as out:
        shutil.copyfileobj(resp, out)
    return vf_jar


def top_level_name(class_entry: str) -> str:
    """autismclient/foo/Bar$1.class -> autismclient/foo/Bar"""
    no_ext = class_entry.removesuffix(".class")
    return no_ext.split("$", 1)[0]


def clean_dep_version(raw: str | None) -> str | None:
    if not raw or isinstance(raw, list):
        return None
    cleaned = re.sub(r"^[~>=^]+", "", str(raw).strip())
    return cleaned or None


def update_libs_versions_toml(state: dict, fabric_mod: dict) -> None:
    if not LIBS_TOML_PATH.exists():
        return
    text = LIBS_TOML_PATH.read_text(encoding="utf-8")
    depends = fabric_mod.get("depends", {})
    updates = {
        "mod-version": state.get("mod_version"),
        "minecraft": clean_dep_version(depends.get("minecraft")) or state.get("mc_version"),
        "fabric-loader": clean_dep_version(depends.get("fabricloader")),
        "fabric-api": clean_dep_version(depends.get("fabric-api")),
    }
    for key, val in updates.items():
        if not val or val == "unknown":
            continue
        text = re.sub(
            rf'^({re.escape(key)}\s*=\s*")[^"]*(")',
            rf"\g<1>{val}\g<2>",
            text,
            flags=re.MULTILINE,
        )
    LIBS_TOML_PATH.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path(".decompile/work/decompile-report.json"))
    parser.add_argument("--classpath-file", type=Path, default=None, help="File with newline-separated JAR paths for Vineflower -e=")
    parser.add_argument("--vineflower-jar", type=Path, default=None, help="Optional local path to Vineflower JAR")
    parser.add_argument("--out-src", type=Path, default=SRC_JAVA_DIR, help="Target Java source root")
    parser.add_argument("--skip-state-update", action="store_true", help="Do not overwrite state.json, class-hashes.json, or libs.versions.toml")
    args = parser.parse_args()

    report = json.loads(args.report.read_text(encoding="utf-8"))
    jar_path = Path(report["jar_path"])
    new_hashes: dict[str, str] = report["new_hashes"]

    changed_entries = set(report["added"]) | set(report["modified"])
    changed_top_levels = {top_level_name(c) for c in changed_entries}
    surviving_top_levels = {top_level_name(c) for c in new_hashes}
    deleted_top_levels = {top_level_name(c) for c in report["deleted"]} - surviving_top_levels

    work_dir = args.report.parent
    classes_dir = work_dir / "classes"
    decompiled_dir = work_dir / "decompiled"
    shutil.rmtree(classes_dir, ignore_errors=True)
    shutil.rmtree(decompiled_dir, ignore_errors=True)
    classes_dir.mkdir(parents=True, exist_ok=True)
    decompiled_dir.mkdir(parents=True, exist_ok=True)

    if changed_top_levels:
        vf_jar = args.vineflower_jar or ensure_vineflower(Path(".decompile/cache"))

        extracted_count = 0
        with zipfile.ZipFile(jar_path, "r") as zf:
            for name in new_hashes:
                if top_level_name(name) in changed_top_levels:
                    dest = classes_dir / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(name))
                    extracted_count += 1

        print(f"Extracted {extracted_count} .class files for {len(changed_top_levels)} top-level classes.")

        vf_args = [
            "-dgs=1",
            "-rsy=1",
            "-rbr=1",
            "-bsm=1",
            "-ind=    ",
        ]
        if args.classpath_file and args.classpath_file.exists():
            for line in args.classpath_file.read_text(encoding="utf-8").splitlines():
                cp_entry = line.strip()
                if cp_entry and Path(cp_entry).exists():
                    vf_args.append(f"-e={cp_entry}")

        cmd = ["java", "-Xmx2G", "-jar", str(vf_jar), *vf_args, str(classes_dir), str(decompiled_dir)]
        print(f"Running Vineflower on {len(changed_top_levels)} top-level classes...")
        res = subprocess.run(cmd, check=False)
        if res.returncode != 0:
            print(f"Vineflower exited with code {res.returncode}", file=sys.stderr)
            return res.returncode

        copied = 0
        for java_file in decompiled_dir.rglob("*.java"):
            rel = java_file.relative_to(decompiled_dir)
            target = args.out_src / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(java_file, target)
            copied += 1
        print(f"Updated {copied} .java files in {args.out_src}.")
    else:
        print("No added or modified classes to decompile.")

    removed = 0
    for top in sorted(deleted_top_levels):
        target = args.out_src / f"{top}.java"
        if target.exists():
            target.unlink()
            removed += 1
    if removed:
        print(f"Removed {removed} deleted .java files from {args.out_src}.")

    if not args.skip_state_update:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(json.dumps(report["state"], indent=2) + "\n", encoding="utf-8")
        HASHES_PATH.write_text(json.dumps(new_hashes, indent=2) + "\n", encoding="utf-8")
        update_libs_versions_toml(report["state"], report["fabric_mod"])
        print("Updated .decompile/state.json, .decompile/class-hashes.json, and gradle/libs.versions.toml.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
