"""Checks the real build-time patches against the checked-out upstream tree.

Runs in the workflow's prepare job, so a patch that no longer applies after an upstream
rebase fails in minutes instead of hours into a build.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from apply_patches import apply_patches, list_patches

ROOT = Path(__file__).resolve().parents[3]
PATCH_DIR = ROOT / ".github/release/patches"
MACOS_SCRIPTS = ("ci/macos/scripts/build-deps.sh", "ci/macos/scripts/build-xstudio.sh")


def _tree_with(tmp_path: Path, rels) -> Path:
    """A scratch git repo holding LF copies of the given upstream files."""
    tree = tmp_path / "tree"
    tree.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=tree, check=True)
    subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=tree, check=True)
    for rel in rels:
        dest = tree / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((ROOT / rel).read_bytes().replace(b"\r\n", b"\n"))
    subprocess.run(["git", "add", "-A"], cwd=tree, check=True)
    return tree


def test_every_patch_applies_to_tree(tmp_path):
    patches = list_patches(PATCH_DIR)
    assert patches
    rels = {r for p in patches for r in re.findall(r"^\+\+\+ b/(\S+)", p.read_text(encoding="utf-8"), re.M)}
    # Raises PatchError naming the stale patch.
    apply_patches(PATCH_DIR, _tree_with(tmp_path, rels))


def test_macos_patch_defaults_preserve_upstream(tmp_path):
    tree = _tree_with(tmp_path, MACOS_SCRIPTS)
    apply_patches(PATCH_DIR, tree)
    bash = shutil.which("bash")
    for rel in MACOS_SCRIPTS:
        subprocess.run([bash, "-n", rel], cwd=tree, check=True)
    deps = (tree / MACOS_SCRIPTS[0]).read_text(encoding="utf-8")
    build = (tree / MACOS_SCRIPTS[1]).read_text(encoding="utf-8")
    assert '--triplet "${VCPKG_TARGET_TRIPLET:-arm-osx}"' in deps
    assert '--preset "${CMAKE_PRESET:-MacOSNinjaRelease}"' in build
    assert "--triplet arm-osx" not in deps and "--preset MacOSNinjaRelease" not in build
