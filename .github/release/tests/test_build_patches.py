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


def _patched_tree(tmp_path: Path) -> Path:
    """A scratch tree holding every file the patches touch, with all patches applied."""
    patches = list_patches(PATCH_DIR)
    assert patches
    rels = {r for p in patches for r in re.findall(r"^\+\+\+ b/(\S+)", p.read_text(encoding="utf-8"), re.M)}
    tree = _tree_with(tmp_path, rels)
    # Raises PatchError naming the stale patch.
    apply_patches(PATCH_DIR, tree)
    return tree


def test_every_patch_applies_to_tree(tmp_path):
    _patched_tree(tmp_path)


def test_macos_patch_defaults_preserve_upstream(tmp_path):
    tree = _patched_tree(tmp_path)
    bash = shutil.which("bash")
    for rel in MACOS_SCRIPTS:
        subprocess.run([bash, "-n", rel], cwd=tree, check=True)
    deps = (tree / MACOS_SCRIPTS[0]).read_text(encoding="utf-8")
    build = (tree / MACOS_SCRIPTS[1]).read_text(encoding="utf-8")
    assert '--triplet "${VCPKG_TARGET_TRIPLET:-arm-osx}"' in deps
    assert '--preset "${CMAKE_PRESET:-MacOSNinjaRelease}"' in build
    assert "--triplet arm-osx" not in deps and "--preset MacOSNinjaRelease" not in build


def test_upstream_ci_fixes(tmp_path):
    tools_rel = "ci/linux/scripts/build-tools.sh"
    otio_rel = "cmake/vcpkg_overlay_ports/opentimelineio/portfile.cmake"
    tree = _patched_tree(tmp_path)
    build = (tree / MACOS_SCRIPTS[1]).read_text(encoding="utf-8")
    tools = (tree / tools_rel).read_text(encoding="utf-8")
    otio = (tree / otio_rel).read_text(encoding="utf-8")
    # bash 3.2 (macOS) treats "${a[@]}" on an empty array as unbound under set -u.
    assert '${cmake_launcher_args[@]+"${cmake_launcher_args[@]}"}' in build
    assert '  "${cmake_launcher_args[@]}"' not in build
    subprocess.run([shutil.which("bash"), "-n", tools_rel], cwd=tree, check=True)
    assert 'install-qt linux desktop "${QT_VERSION}" linux_gcc_64' in tools
    assert "-DCMAKE_WINDOWS_EXPORT_ALL_SYMBOLS=ON" in otio
    rocky = (tree / "ci/linux/dockerfiles/rocky9.toolchain.Dockerfile").read_text(encoding="utf-8")
    assert "python3.12 python3.12-pip" in rocky
    assert "ln -s /usr/bin/python3.12 /opt/vcpkg-python/bin/python3" in rocky
    # The PATH shim must come after build-tools.sh, which runs on the system python3.
    assert rocky.index("build-tools.sh\n") < rocky.index("ENV PATH=/opt/vcpkg-python/bin")
    assert "ARG AUTOCONF_SHA256=afb181a76e1ee72832f6581c0eddf8df032b83e2e0239ef79ebedc4467d92d6e" in rocky
    assert 'sha256sum -c -' in rocky and "./configure --prefix=/usr/local" in rocky
    py = (tree / "src/embedded_python/src/CMakeLists.txt").read_text(encoding="utf-8")
    assert "install(DIRECTORY ${VCPKG_INSTALLED_DIR}/${VCPKG_TARGET_TRIPLET}/tools/python3 DESTINATION bin)" in py
    assert "../../../vcpkg_installed" not in py
    nuget = (tree / ".github/actions/setup-nuget-credentials/action.yml").read_text(encoding="utf-8")
    assert "if ! command -v mono >/dev/null 2>&1 && command -v brew >/dev/null 2>&1; then" in nuget
    osx = (tree / "cmake/vcpkg_triplets/x64-osx.cmake").read_text(encoding="utf-8")
    assert 'if(PORT STREQUAL "openssl")\n    set(VCPKG_CONFIGURE_MAKE_OPTIONS no-asm)\nendif()' in osx
