# xSTUDIO Studio Release Builds Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A GitHub Actions workflow on the fork `aramadan0096/xstudio` builds five packages from upstream `develop`: a Windows x86_64 NSIS installer and portable zip, macOS arm64 and x86_64 dmgs, and a Linux x86_64 tarball built on Rocky 9. It publishes them as a GitHub Release when a `studio-v*` tag is pushed.

**Architecture:** This copies the OpenRV fork's release pipeline (`E:\Scripts\OP_fork`, commits `1f23ec17..a4b89f0e`, 2026-12-10/11).
- One new workflow, `release-builds.yml`, calls upstream `develop`'s CI build scripts (`ci/{windows,macos,linux}/scripts/*`) and its composite actions (`bootstrap-vcpkg`, `setup-nuget-credentials`) without changing them.
- Release-only logic lives in small, unit-tested scripts under `.github/release/`. It runs the install and packaging steps that upstream CI never runs.
- Upstream files are never edited in git. A change to upstream code ships as a patch that `.github/release/patches/` applies at build time.

**Tech Stack:**
- GitHub Actions: `windows-2022`, `macos-15`, `macos-15-intel`, `ubuntu-latest` + Docker.
- vcpkg in manifest mode, with a NuGet binary cache on GitHub Packages (inherited from upstream CI).
- Qt 6.8.3 via aqtinstall, and CMake/CPack with NSIS.
- Python 3 (stdlib at runtime; pytest and PyYAML for tests), bash, actionlint, shellcheck.
- `otool`/`codesign`/`hdiutil` on macOS; `ldd` on Linux.

**Spec:** No separate spec. The decisions are in "Design decisions" below. The precedent is `E:\Scripts\OP_fork\docs\superpowers\specs\2026-12-10-release-builds-design.md` and its operator guide `E:\Scripts\OP_fork\.github\release\README.md`. Executors read both before Task 1.

## Design decisions

These were made with the user on 2026-12-11.

**Base branch:**
- Fork branch `studio/develop` = upstream `develop` plus new files only.
- That base is Qt 6.8.3 (CY2026), vcpkg baseline `9fa95bf687fa6ae7f2da0673a8067e5fc1515c27`, and `XSTUDIO_GLOBAL_VERSION "1.4.0"`.
**Platforms (all five packages in the first release):**

| Package | Runner | Built by |
|---|---|---|
| `xSTUDIO-<version>-windows-x86_64-setup.exe` | `windows-2022` | CMake target `package` (CPack NSIS, already in `CMakeLists.txt`) |
| `xSTUDIO-<version>-windows-x86_64-portable.zip` | `windows-2022` | CMake target `portable` (already in `cmake/portable.cmake`) |
| `xSTUDIO-<version>-macos-arm64.dmg` | `macos-15` | target `install` (macdeployqt + `scripts/macos_finalise_bundle.py`, ad-hoc signed), then our dmg |
| `xSTUDIO-<version>-macos-x86_64.dmg` | `macos-15-intel` | same, with triplet `x64-osx` and preset `MacOSIntelNinjaRelease` (patch 0001) |
| `xSTUDIO-<version>-linux-x86_64-rocky9.tar.gz` | `ubuntu-latest` + upstream's `rocky9` toolchain image | `install`, then our bundling (Qt, vcpkg libs and a relocatable launcher) |

**Calls made by the author, not the user (check these):**
- `studio/develop` becomes the fork's default branch, because `workflow_dispatch` and tag-run cache restores only work from the default branch.
- Public releases ship vcpkg's ffmpeg as `vcpkg.json` configures it (GPL features: x264, x265). The OpenRV fork recorded its codec licensing as an explicit user decision (amendment 2026-12-11); this plan inherits upstream's choice unchanged.
- One workflow file: a `prepare` job, three build jobs (`windows`, a `macos` matrix, `linux`) and a `publish` job. This matches OpenRV.
- Tag format `studio-v<X.Y.Z>-<n>`. `X.Y.Z` must equal `XSTUDIO_GLOBAL_VERSION` in the tagged `CMakeLists.txt`. The trigger is `studio-*`, so a malformed tag still reaches `prepare` and is rejected there with a message.
- Dispatch runs never publish. Re-running a tag overwrites the release assets.
- Release builds do not use sccache: builds stay clean, and there are fewer moving parts. The NuGet vcpkg binary cache is kept, and it is the main speed lever.
- No macOS deployment-target floor in v1. `verify_macos.py` runs in report-only mode and records each binary's `minos`. Enforcing a floor is a later decision. Qt 6.8 needs macOS 12 or later anyway.
- macOS apps are only ad-hoc signed (what `macos_finalise_bundle.py` already does with `CODESIGN_IDENTITY="-"`). There is no notarization and no Windows code signing.
- The Linux launcher is our own `bin/xstudio`, which replaces upstream's `xstudio.sh`. That file hardcodes `@CMAKE_INSTALL_PREFIX@` and `/home/ted/Qt/5.15.2`. Our launcher does not run `xstudio_desktop_integration`; the README explains how to run it once by hand.
- Ubuntu 24.04 Linux packages are out of scope. Rocky 9 (glibc 2.34) is the single baseline.

## Global Constraints

- Work on branch `studio/develop`, created from `upstream/develop` (`git fetch upstream && git switch -c studio/develop upstream/develop`). Push only to `origin` (`aramadan0096/xstudio`), never to `upstream`.
- Never edit upstream-owned files: `cmake/`, `src/`, `ci/`, `scripts/`, `CMakeLists.txt`, `CMakePresets.json`, `vcpkg.json`, existing `.github/workflows/*` and `.github/actions/*`. Change them only through `.github/release/patches/NNNN-*.patch`.
- Pins are read from upstream files, never repeated in the workflow:
  - The Qt version comes from `ci/<os>/versions.env` (`QT_VERSION=6.8.3`).
  - The vcpkg baseline comes from `vcpkg.json`.
- Runners: `windows-2022` (never `windows-latest`: its MSVC 14.51 breaks Qt, per upstream `build.yml`), `macos-15` (arm64), `macos-15-intel` (x86_64), `ubuntu-latest` (Linux, running Docker).
- Build jobs set `timeout-minutes: 360`.
- Linux triplet `x64-xstudio-linux-rocky9`, preset `LinuxRocky9NinjaRelease`, toolchain image from `ci/linux/dockerfiles/rocky9.toolchain.Dockerfile`.
- Tags:
  - The workflow trigger is `studio-*`. A valid tag matches the regex `^studio-v(\d+\.\d+\.\d+)-(\d+)$`.
  - The version for a tag run is the tag minus `studio-` (for example `v1.4.0-1`). For a dispatch run it is `<X.Y.Z>-dev-<sha7>`.
- Package names: exactly the five in the Design decisions table, with `<version>` as computed above.
- Permissions:
  - Top level: `contents: read`.
  - Build jobs: `contents: read` and `packages: write` (the NuGet cache push).
  - `publish`: `contents: write`.
- Pin every third-party action to a full commit SHA, with a version comment.
  - Reuse the OpenRV fork's pins verbatim:
    - `actions/checkout@de0fac2e4500dabe0009e67214ff5f5447ce83dd # v6.0.2`
    - `actions/setup-python@f677139bbe7f9c59b41e40162b753c062f5d49a3`
    - `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2`
    - `actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2`
    - `actions/cache@55cc8345863c7cc4c66a329aec7e433d2d1c52a9 # v6.1.0`
    - `softprops/action-gh-release@a06a81a03ee405af7f2048a818ed3f03bbf83c7b # v2.5.0`
  - Look up new pins (`ilammy/msvc-dev-cmd`, `docker/login-action`, `docker/setup-buildx-action`) on their release pages. Never write a SHA from memory.
- Python scripts run on Python 3.9 and 3.11. Use `from __future__ import annotations`, and only the stdlib at runtime.
- Test stubs that tests put on `PATH` must be `chmod +x`. `prepare` runs on Linux, which skips non-executable stubs; Git Bash on Windows hides this (OpenRV `a4b89f0e`).
- Run the tests with `python -m pytest .github/release/tests -q` from the repo root.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **A tag pointing at the wrong code or in the wrong format**, for example `studio-v1.4.1-1` on a commit whose `CMakeLists.txt` says 1.4.0, or `studio-1.4.0-1` without the `v`. Expected: `prepare` fails within minutes, before any multi-hour build, and names both versions. (Task 1, `test_tag_version_mismatch_fails`, `test_malformed_tag_fails`)
2. **An upstream rebase that makes a build-time patch stale.** Expected: `prepare` fails and names the patch. The 3–6 h build jobs never start. (Task 2, `test_every_patch_applies_to_tree`)
3. **A Linux bundle that loads a library from the build host** (`/opt/qt`, `vcpkg_installed`, `/src`) instead of from the bundle, or that breaks when extracted to a path containing spaces. Expected: `verify_linux.py` names every offending ELF and library and fails the job. (Task 5, `test_flags_host_paths`, `test_launcher_handles_spaces`)
4. **CPack or `portable` output names that drift upstream** (zero or two matching files). Expected: `collect_windows.py` fails and names the glob and the matches, instead of publishing a wrong or missing file. (Task 3, `test_zero_or_many_matches_fail`)
5. **Re-running a tag whose GitHub Release already exists.** Expected: the assets are replaced, with no error and no duplicates. (Task 6, `test_publish_overwrites_and_is_tag_only`)

---

## File Structure

```
.github/release/
  release_meta.py            # version computation + release notes (Task 1)
  requirements-test.txt      # pytest, pyyaml, actionlint-py, shellcheck-py (Task 1)
  apply_patches.py           # build-time patch applier, ported from OP_fork (Task 2)
  patches/0001-macos-ci-arch-overrides.patch   # env overrides for triplet/preset (Task 2)
  collect_windows.py         # locate + rename NSIS exe and portable zip, CRT check (Task 3)
  package-macos.sh           # codesign verify + dmg with hdiutil retry (Task 4)
  verify_macos.py            # Mach-O linkage/minos report, ported from OP_fork (Task 4)
  package-linux.sh           # runs in rocky9 container: install, bundle, tar (Task 5)
  linux-launcher.sh          # relocatable bin/xstudio template (Task 5)
  verify_linux.py            # ldd-based bundle gate (Task 5)
  README.md                  # operator + artist guide (Task 6)
  tests/conftest.py, tests/fixtures/, tests/test_*.py
.github/workflows/release-builds.yml   # (Task 6)
```

---

### Task 1: Release metadata and test scaffolding

**Files:**
- Create: `.github/release/release_meta.py`, `.github/release/requirements-test.txt`, `.github/release/tests/conftest.py`
- Test: `.github/release/tests/test_release_meta.py`
- Port from: `E:\Scripts\OP_fork\.github\release\release_meta.py` and its tests. Replace the RV version parsing and the notes content.

**Interfaces:**
- Produces:
  - `xstudio_version(cmakelists_text: str) -> str`: reads `set(XSTUDIO_GLOBAL_VERSION "1.4.0" ...)`, case-insensitive. Raises `ValueError` if the line is missing.
  - `compute_version(ref_type: str, ref_name: str, sha: str, upstream: str) -> str`. Raises `ValueError` on a malformed or mismatched tag.
  - `render_notes(version: str, upstream: str, sha: str, qt_version: str, patches: list[str]) -> str`.
  - CLI `release_meta.py version --ref-type T --ref-name N --sha S --cmakelists PATH`. Writes `version=` and `upstream_version=` to `$GITHUB_OUTPUT` and exits 1 on `ValueError`.
  - CLI `release_meta.py notes --version V --upstream-version U --sha S --qt-version Q --patch-dir DIR --out FILE`.
- `requirements-test.txt`: copy OP_fork's pins verbatim.

- [ ] **Step 1: Write the failing tests**

```python
CMAKE = 'set(XSTUDIO_GLOBAL_VERSION "1.4.0" CACHE STRING "Version string")\n'

def test_xstudio_version(): assert xstudio_version(CMAKE) == "1.4.0"
def test_missing_version_raises():
    with pytest.raises(ValueError): xstudio_version("project(x)")
def test_tag_version(): assert compute_version("tag", "studio-v1.4.0-1", "a"*40, "1.4.0") == "v1.4.0-1"
def test_dispatch_version():
    assert compute_version("branch", "studio/develop", "1a2b3c4d5e"+"0"*30, "1.4.0") == "1.4.0-dev-1a2b3c4"
def test_tag_version_mismatch_fails():
    with pytest.raises(ValueError, match=r"1\.4\.1.*1\.4\.0"): compute_version("tag", "studio-v1.4.1-1", "a"*40, "1.4.0")
@pytest.mark.parametrize("tag", ["studio-1.4.0-1", "studio-v1.4.0", "v1.4.0", "studio-v1.4-1"])
def test_malformed_tag_fails(tag):
    with pytest.raises(ValueError): compute_version("tag", tag, "a"*40, "1.4.0")
def test_notes_contents():
    n = render_notes("v1.4.0-1", "1.4.0", "f"*40, "6.8.3", ["0001-macos-ci-arch-overrides.patch"])
    for s in ["v1.4.0-1", "1.4.0", "develop", "f"*40, "Qt 6.8.3", "0001-macos-ci-arch-overrides.patch",
              "xattr -dr com.apple.quarantine", "More info", "Run anyway", "Rocky", "glibc 2.34"]:
        assert s in n
def test_notes_no_patches(): assert "Build-time patches: none" in render_notes("v", "1.4.0", "s", "6.8.3", [])
def test_cli_version_writes_github_output(tmp_path, monkeypatch): ...  # same shape as OP_fork's test
```

- [ ] **Step 2: Run the tests and confirm they fail.** Run: `python -m pip install -r .github/release/requirements-test.txt && python -m pytest .github/release/tests/test_release_meta.py -q`. Expected: import error for `release_meta`.
- [ ] **Step 3: Implement `release_meta.py`.**
  - Version regex: `(?i)set\(\s*XSTUDIO_GLOBAL_VERSION\s+"(\d+\.\d+\.\d+)"`.
  - The notes use OP_fork's sections: Build, Build-time patches, Installing.
  - Installing must cover:
    - macOS: right-click › Open on first launch, or `xattr -dr com.apple.quarantine /Applications/xSTUDIO.app`.
    - Windows: run the setup exe or unzip the portable zip; if SmartScreen warns, More info › Run anyway.
    - Linux: `tar xzf`, then `./xSTUDIO-<version>/bin/xstudio`. Needs glibc 2.34+ (Rocky/RHEL 9, Ubuntu 22.04+).
- [ ] **Step 4: Run the tests and confirm they pass.** Same command. Expected: all pass.
- [ ] **Step 5: Commit.** `git add .github/release && git commit -m "feat(release): version and release-notes metadata"`

---

### Task 2: Build-time patches, and the Intel macOS patch

**Files:**
- Create: `.github/release/apply_patches.py`, `.github/release/.gitattributes` (`*.patch -text`), `.github/release/patches/0001-macos-ci-arch-overrides.patch`
- Test: `.github/release/tests/test_apply_patches.py`, `.github/release/tests/test_build_patches.py`
- Port from: OP_fork `apply_patches.py`, `test_apply_patches.py` and `test_build_patches.py`, unchanged except for paths.

**Interfaces:**
- Produces: CLI `python .github/release/apply_patches.py .github/release/patches`.
  - It applies `*.patch` in name order with `git apply --index --whitespace=nowarn`.
  - An empty directory is a no-op. A missing directory fails.
  - A failing patch exits 1 with `::error::` and the patch name, and rolls back the patches already applied.
- Patch 0001 changes `ci/macos/scripts/build-deps.sh` and `ci/macos/scripts/build-xstudio.sh` only:
  - `--triplet arm-osx` becomes `--triplet "${VCPKG_TARGET_TRIPLET:-arm-osx}"`.
  - `--preset MacOSNinjaRelease` becomes `--preset "${CMAKE_PRESET:-MacOSNinjaRelease}"`, including the matching `log` line.
  - The defaults keep upstream's behaviour. The patch header says why: upstream CI is arm64-only, and the Intel package needs `x64-osx` with `MacOSIntelNinjaRelease`.

- [ ] **Step 1: Port the tests.** Keep OP_fork's `test_empty_dir_is_noop`, `test_failing_patch_names_file` and the rollback tests. `test_build_patches.py` must contain:
  - `test_every_patch_applies_to_tree`: runs `git apply --check` for each patch against the checked-out tree.
  - `test_macos_patch_defaults_preserve_upstream`: applies 0001 in a temporary copy of the two scripts, runs `bash -n` on each, and greps for `${VCPKG_TARGET_TRIPLET:-arm-osx}` and `${CMAKE_PRESET:-MacOSNinjaRelease}`.
- [ ] **Step 2: Run the tests and confirm they fail.** Run: `python -m pytest .github/release/tests/test_apply_patches.py .github/release/tests/test_build_patches.py -q`. Expected: fail (no script, no patch).
- [ ] **Step 3: Port `apply_patches.py`.** Write 0001 in a scratch edit, run `git diff -- ci/macos > .github/release/patches/0001-macos-ci-arch-overrides.patch`, add the header comment, then `git checkout -- ci/macos`.
- [ ] **Step 4: Run the tests and confirm they pass.** Run `git status --short ci/`. Expected: empty, so no upstream file is modified.
- [ ] **Step 5: Commit.** `git commit -m "feat(release): build-time patch applier and Intel macOS overrides"`

---

### Task 3: Windows package collection

**Files:**
- Create: `.github/release/collect_windows.py`
- Test: `.github/release/tests/test_collect_windows.py`

**Interfaces:**
- Produces: `collect(build_dir: Path, version: str, out_dir: Path) -> list[Path]`.
  - It finds exactly one `build_dir/xSTUDIO-*-win64.exe` (CPack NSIS) and exactly one `build_dir/xSTUDIO-*-win64-portable.zip`.
  - It copies them to `out_dir` as `xSTUDIO-<version>-windows-x86_64-setup.exe` and `xSTUDIO-<version>-windows-x86_64-portable.zip`.
  - It raises `ValueError` if either glob matches zero or several files, with the glob and the matches in the message.
- `check_portable_crt(zip_path: Path) -> list[str]`: returns which of `vcruntime140.dll`, `vcruntime140_1.dll` and `msvcp140.dll` are missing under `*/bin/` in the zip. `include(InstallRequiredSystemLibraries)` is expected to put them there.
- CLI `collect_windows.py --build-dir build --version V --out dist`. If CRT DLLs are missing, it prints `::warning::` with the names and still exits 0.

- [ ] **Step 1: Write the failing tests:** `test_collect_renames_both`, `test_zero_or_many_matches_fail` (parametrized over zero files and two files), `test_crt_missing_reported`, `test_crt_present_ok`. Use fake files built with `zipfile` in `tmp_path`.
- [ ] **Step 2: Run and confirm they fail.** Run: `python -m pytest .github/release/tests/test_collect_windows.py -q`.
- [ ] **Step 3: Implement `collect_windows.py`** per the Interfaces block (`shutil.copy2`, `zipfile.ZipFile.namelist`).
- [ ] **Step 4: Run and confirm they pass.**
- [ ] **Step 5: Commit.** `git commit -m "feat(release): collect Windows installer and portable zip"`

---

### Task 4: macOS dmg and verify report

**Files:**
- Create: `.github/release/package-macos.sh`, `.github/release/verify_macos.py`, `.github/release/tests/fixtures/otool_*.txt`
- Test: `.github/release/tests/test_package_macos.py`, `.github/release/tests/test_verify_macos.py`
- Port from: OP_fork `package-macos.sh`, `verify_macos.py`, their tests and the otool fixtures.

**Interfaces:**
- `package-macos.sh <app> <version> <arch> <out_dir>`:
  - It runs `codesign --verify --deep --strict --verbose=2 "$app"`.
  - If verification fails, it re-signs once with `codesign --force --deep --sign -` and verifies again. It fails if the second check fails.
  - Then it runs `ditto` into a staging folder with an `/Applications` symlink, then `hdiutil create -volname "xSTUDIO <version>" -format UDZO`, retried 5 times with `HDIUTIL_RETRY_DELAY` (default 10).
  - It prints `<out_dir>/xSTUDIO-<version>-macos-<arch>.dmg`.
  - It does not re-sign unconditionally, because `macos_finalise_bundle.py` already signs as its last step.
- `verify_macos.py --app build/xSTUDIO.app --arch {arm64,x86_64} --report verify-report.txt [--max-minos X] [--report-only]`.
  - Port OP_fork's checks: Mach-O by magic, including fat and fat64; allowed dylib prefixes; LC_RPATH not under `/opt/homebrew`, `/usr/local`, `/Users/` or the workspace; `lipo` architecture.
  - `--max-minos` is optional, and the minos check is skipped when it is absent. The report always lists the highest `minos` seen.
  - Drop OP_fork's `--fallback-app`, RV interpreter discovery and the `DYLD_PRINT_LIBRARIES` Python import check. xstudio embeds Python in the app, with no standalone interpreter to call. Task 9's Python console check covers it.

- [ ] **Step 1: Port the tests.** Adjust names (`xSTUDIO.app`) and keep `test_java_class_is_not_macho`, `test_iter_skips_symlinks_and_handles_spaces`, the fat64 test and the hdiutil retry test (stubbed `hdiutil`, `codesign` and `ditto`, all `chmod +x`). Add:
  - `test_minos_skipped_without_max`: no failure when no `--max-minos` is given, and the report contains `max minos:`.
  - `test_resign_only_when_verify_fails`: the `codesign` stub fails the first `--verify`. Assert exactly one `--force` call.
- [ ] **Step 2: Run and confirm they fail.** Run: `python -m pytest .github/release/tests/test_package_macos.py .github/release/tests/test_verify_macos.py -q`.
- [ ] **Step 3: Implement** both scripts per the Interfaces block.
- [ ] **Step 4: Run and confirm they pass, then run `shellcheck .github/release/package-macos.sh`.** Expected: clean.
- [ ] **Step 5: Commit.** `git commit -m "feat(release): macOS dmg packaging and linkage report"`

---

### Task 5: Linux relocatable tarball (the highest-risk task, with no precedent)

The OpenRV fork has no Linux job, and upstream's Linux install is not relocatable. Plan for trial and error here.

**Files:**
- Create: `.github/release/package-linux.sh`, `.github/release/linux-launcher.sh`, `.github/release/verify_linux.py`, `.github/release/tests/fixtures/ldd_*.txt`
- Test: `.github/release/tests/test_verify_linux.py`, `.github/release/tests/test_linux_launcher.py`

**Interfaces:**
- `package-linux.sh <version> <out_dir>` runs inside the rocky9 toolchain container, with the repo at `/src/xstudio`, `QT_ROOT=/opt/qt` and `QT_VERSION` from `ci/linux/versions.env`. It runs these steps in order:
  1. `cmake --install /src/xstudio/build --prefix "$stage"`, where `stage=$out_dir/xSTUDIO-<version>`.
  2. Copy `${QT_ROOT}/${QT_VERSION}/gcc_64/lib/*.so*` and `qml/` to `$stage/qt/`. Copy only these plugin subdirectories, to `$stage/qt/plugins/`: `platforms`, `xcbglintegrations`, `imageformats`, `iconengines`, `platforminputcontexts`, `tls`. Unused plugins (`sqldrivers` and the like) pull in libraries that artists don't have.
  3. Copy `/src/xstudio/vcpkg_installed/x64-xstudio-linux-rocky9/lib/*.so*` to `$stage/lib/`. Copy the Python stdlib to `$stage/lib/` too, if the spike (Step 1) shows the embedded interpreter needs it.
  4. Install `linux-launcher.sh` as `$stage/bin/xstudio`, which replaces upstream's.
  5. Run `tar -C "$out_dir" -czf "$out_dir/xSTUDIO-<version>-linux-x86_64-rocky9.tar.gz" "xSTUDIO-<version>"`.
- `linux-launcher.sh` resolves its own directory with `readlink -f`, then exports these variables relative to the bundle root and `exec`s `bin/xstudio.bin "$@"`:
  - `XSTUDIO_ROOT=<root>/share/xstudio`
  - `LD_LIBRARY_PATH=<root>/share/xstudio/lib:<root>/lib:<root>/qt/lib`
  - `QT_PLUGIN_PATH=<root>/qt/plugins`
  - `QML2_IMPORT_PATH=<root>/qt/qml`
  - `PYTHONPATH=<root>/lib/python`
- `verify_linux.py --bundle DIR --report FILE [--report-only]` finds every ELF file by magic (`\x7fELF`) and runs `ldd` on each with the launcher's `LD_LIBRARY_PATH`.
  - It fails on any `not found` line.
  - It fails on any dependency that resolves under `/opt/qt`, `/src/` or `vcpkg_installed`, or anywhere outside the bundle and outside `/lib64`, `/usr/lib64`, `/lib` and `/usr/lib`.
  - It reports every offender in one pass. Exit codes match OP_fork's verify: 0 clean, 1 offenses, 2 no bundle.
  - Libraries the host must provide are a fixed list: `LINUX_RUNTIME_PACKAGES = ["python3", "mesa-libGL", "mesa-libEGL", "libglvnd-glx", "libxkbcommon", "libxkbcommon-x11", "fontconfig", "freetype", "alsa-lib", "pulseaudio-libs", "libX11", "libxcb", "xcb-util-wm", "xcb-util-image", "xcb-util-keysyms", "xcb-util-renderutil", "xcb-util-cursor"]`.
    - The workflow installs exactly this list in the verify container, and the README repeats it for artists.
    - A `not found` that persists with these installed is a missing bundle library. Add the package to the list only after checking that a stock desktop provides it.
- Core functions, to unit-test without `ldd`:
  - `parse_ldd(text: str) -> list[tuple[str, str | None]]`
  - `offenses(elf: str, deps: list[tuple[str, str | None]], bundle: Path) -> list[str]`

- [ ] **Step 1: Spike (no commit).**
  - Pull the rocky9 toolchain image from the fork's GHCR. The tag is printed by `ensure-toolchain-image.sh`; build the image locally if it isn't there.
  - Inside it, run upstream `build-deps.sh` and `build-xstudio.sh`, then `cmake --install build --prefix /tmp/stage`.
  - Run `ldd /tmp/stage/bin/xstudio.bin` and the plugin `.so` files, and record each library and where it resolves from.
  - Record where the embedded Python looks for its stdlib (`src/embedded_python` sets `PYTHONHOME` on Linux).
  - Write the findings as a comment at the top of `package-linux.sh`. If the spike needs Docker on a Linux host, the user runs it, or it runs as the stage-1 CI job (Task 7).
- [ ] **Step 2: Write the failing tests:**
  - `test_parse_ldd_variants`: fixtures covering `=> /path (0x..)`, `not found`, the vdso line and the bare `/lib64/ld-linux-x86-64.so.2` line.
  - `test_flags_host_paths`: `/opt/qt/...`, `/src/xstudio/vcpkg_installed/...` and `not found` are all reported.
  - `test_bundle_and_system_ok`.
  - `test_launcher_handles_spaces`: copy the launcher into `tmp_path / "x studio" / "bin"` with a stub `xstudio.bin` (`chmod +x`) that prints `$LD_LIBRARY_PATH|$XSTUDIO_ROOT|$1`. Assert that the paths contain `x studio` and that the argument `a b` passes through as one argument.
- [ ] **Step 3: Run and confirm they fail.** Run: `python -m pytest .github/release/tests/test_verify_linux.py .github/release/tests/test_linux_launcher.py -q`.
- [ ] **Step 4: Implement** the three files per the Interfaces block and the Step 1 findings.
- [ ] **Step 5: Run and confirm they pass, then run `shellcheck .github/release/package-linux.sh .github/release/linux-launcher.sh`.**
- [ ] **Step 6: Commit.** `git commit -m "feat(release): relocatable Linux tarball and ldd gate"`

---

### Task 6: The workflow, its structural test, and the README

**Files:**
- Create: `.github/workflows/release-builds.yml`, `.github/release/README.md`
- Test: `.github/release/tests/test_workflow.py` (port OP_fork's file and adapt its assertions)

**Interfaces:**
- Consumes: every CLI from Tasks 1–5, and the upstream scripts `ci/windows/scripts/build-deps.ps1`, `ci/windows/scripts/build-xstudio.ps1`, `ci/macos/scripts/build-deps.sh`, `ci/macos/scripts/build-xstudio.sh`, `ci/linux/scripts/ensure-toolchain-image.sh` and `ci/linux/scripts/run-build-container.sh`, plus `./.github/actions/bootstrap-vcpkg` and `./.github/actions/setup-nuget-credentials`.
- Job shape. Copy each upstream job's env and step order from `upstream/develop:.github/workflows/build.yml`, with these differences:
  - **Every build job:**
    - Remove the sccache steps.
    - Do not copy upstream's step ceilings `TIMEOUT_DEPS_MINUTES` (120) and `TIMEOUT_BUILD_MINUTES` (60). The fork's NuGet feed starts empty, so a cold deps step would die at 2 h. Rely on the job's 360-minute limit.
    - Set `BUILD_TESTING: OFF`, `JOBS: "4"`, and `VCPKG_BINARY_SOURCES` with `FEED_URL` exactly as upstream.
    - After checkout, run `apply_patches.py`.
    - Upload `pkg-<os>-<arch>` with `if-no-files-found: error`.
  - **`prepare`** (ubuntu-latest): install `requirements-test.txt`, then run pytest, `actionlint .github/workflows/release-builds.yml`, `shellcheck .github/release/*.sh`, and `release_meta.py version`. Outputs `version`, `upstream_version` and `qt_version` (read from `ci/windows/versions.env`).
  - **`windows`:**
    - Keep upstream's order: bootstrap-vcpkg, then NuGet, then `ilammy/msvc-dev-cmd`. msvc-dev-cmd overwrites `VCPKG_ROOT`, so pass `VCPKG_ROOT` again on the deps and build steps.
    - Steps: `build-deps.ps1`, then `build-xstudio.ps1`.
    - Then `cmake --build build --target package`, then `cmake --build build --target portable`, then `python .github/release/collect_windows.py --build-dir build --version $VERSION --out dist`.
    - Before `package`, check that `makensis` is on `PATH`. If it is missing, run `choco install nsis -y` and add its folder to `GITHUB_PATH`.
  - **`macos`:**
    - Matrix with `fail-fast: false`:
      - `{os: macos-15, arch: arm64, triplet: arm-osx, preset: MacOSNinjaRelease}`
      - `{os: macos-15-intel, arch: x86_64, triplet: x64-osx, preset: MacOSIntelNinjaRelease}`
    - Pass `VCPKG_TARGET_TRIPLET` and `CMAKE_PRESET` from the matrix to `build-deps.sh` and `build-xstudio.sh`.
    - Then `cmake --build build --target install`, which produces `build/xSTUDIO.app`.
    - Then `verify_macos.py --app build/xSTUDIO.app --arch $ARCH --report verify-report.txt --report-only`, with `if: always()`, `continue-on-error: true`, uploaded as `verify-macos-<arch>`.
    - Then `package-macos.sh`.
    - The Qt cache key must include the arch: `qt-<ver>-mac-clang64-imageformats-pdf-<arch>`.
  - **`linux`:**
    - `DEPS_TAG=rocky9`, `DEPS_FILE=ci/linux/dockerfiles/rocky9.toolchain.Dockerfile` and `VCPKG_TARGET_TRIPLET=x64-xstudio-linux-rocky9`.
    - Steps: buildx and GHCR login, `ensure-toolchain-image.sh`, bootstrap-vcpkg, `run-build-container.sh deps`, then `run-build-container.sh build`.
    - `run-build-container.sh build` requires the sccache binary, so set `SCCACHE_BIN_DIR` and install sccache through upstream's `install-sccache.sh`. The cache itself stays unrestored and unsaved.
    - Then `docker run --rm -v "$PWD:/src/xstudio" -v "$VCPKG_ROOT:/src/vcpkg" -e QT_ROOT=/opt/qt "$DEPS_IMAGE" bash /src/xstudio/.github/release/package-linux.sh "$VERSION" /src/xstudio/dist`.
    - Then run `verify_linux.py` on the extracted tarball inside a plain `rockylinux:9` container (no Qt, no toolchain). First run `dnf install -y` with `LINUX_RUNTIME_PACKAGES`: the workflow reads that list with `python3 -c "import verify_linux; print(' '.join(verify_linux.LINUX_RUNTIME_PACKAGES))"`, after installing `python3` on its own. It is report-only in stage 1, and the report is uploaded as `verify-linux-x86_64`.
  - **`publish`:**
    - `if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/studio-v')`, `needs: [prepare, windows, macos, linux]`.
    - Download `pkg-*` with `merge-multiple`, run `sha256sum -- * > SHA256SUMS.txt`, then `release_meta.py notes`.
    - Use `softprops/action-gh-release` with `overwrite_files: true`, `fail_on_unmatched_files: true`, and `prerelease: true` until Task 8 clears it.
- Triggers: `push: tags: ["studio-*"]` and `workflow_dispatch` (no inputs). `concurrency: release-builds-${{ github.ref }}`, with `cancel-in-progress: false`.

- [ ] **Step 1: Port `test_workflow.py` and adapt it:**
  - `test_triggers`, `test_least_privilege`: only build jobs carry `packages: write`, and only `publish` carries `contents: write`.
  - `test_publish_overwrites_and_is_tag_only`, `test_all_actions_pinned`.
  - `test_runners_and_timeouts`: `windows-2022`, both macOS runners, every build job at 360.
  - `test_macos_matrix_triplets`.
  - `test_no_sccache_cache_steps`: no step `uses` `actions/cache` with an `sccache` key.
  - `test_no_step_timeouts`: no step in a build job has `timeout-minutes`, and no `TIMEOUT_*_MINUTES` env var exists.
  - `test_patches_applied_first`: in every build job, `apply_patches.py` comes directly after checkout.
  - `test_upload_names`: `pkg-windows-x86_64`, `pkg-macos-${{ matrix.arch }}`, `pkg-linux-x86_64`.
- [ ] **Step 2: Run and confirm they fail.** Run: `python -m pytest .github/release/tests/test_workflow.py -q`.
- [ ] **Step 3: Write `release-builds.yml`** per the Interfaces block. Look up the new action SHAs.
- [ ] **Step 4: Run the whole suite, then `actionlint .github/workflows/release-builds.yml`.** Expected: all pass and no lint output.
- [ ] **Step 5: Write `README.md`.** Mirror OP_fork's sections, adapted to xstudio:
  - Branches, Cutting a release, Syncing with upstream (`git rebase upstream/develop`), Adding a build-time patch, Installing (artists, all three OSes), Known limits.
  - Cache notes: the NuGet feed is keyed by vcpkg ABI hash, so it never goes stale. The Qt cache key includes the Qt version.
  - Note that upstream `build.yml` doesn't trigger on `studio/develop` pushes (it is branch-filtered to `main`/`develop`), and that `clang-format-check.yml` runs on every push.
- [ ] **Step 6: Commit.** `git commit -m "feat(release): release-builds workflow and operator README"`

---

### Task 7: Stage 1 on the fork: pipeline and timings (needs the user)

- [ ] **Step 1:** The user pushes `studio/develop` to `origin` and makes it the default branch (Settings › General).
- [ ] **Step 2:** The user enables Actions on the fork, and gives the workflow package write access to the fork's NuGet feed (Settings › Actions › Workflow permissions).
- [ ] **Step 3: Start a manual run (Actions › Studio Release Builds › Run workflow).**
  - Expected: all four build jobs produce `pkg-*` artifacts, and `publish` is skipped.
  - The first run is a cold vcpkg build. A job that hits the 6 h limit can be re-run: every port that finished was already pushed to NuGet.
- [ ] **Step 4:** Record each job's duration, the `verify-macos-*` max minos and the `verify-linux` offenders in the README "Known limits" section. Fix failures with build-time patches or script changes, batching fixes per run because each cold run takes hours.
- [ ] **Step 5: Commit** the fixes and the timings.

### Task 8: Stage 2: enforcing gates and the first tag

- [ ] **Step 1:** Make `verify_linux.py` enforcing (remove `--report-only`) once the stage-1 report is clean. Keep macOS report-only unless the user picks a minimum macOS.
- [ ] **Step 2:** Re-run on dispatch. Expected: green.
- [ ] **Step 3:** Run `git tag studio-v1.4.0-1 && git push origin studio-v1.4.0-1`. Expected: a GitHub Release with five packages and `SHA256SUMS.txt`.

### Task 9: Acceptance on real machines (needs the user)

- [ ] On Windows 10/11, the setup exe and the portable zip each: launch, open an EXR sequence and a MOV, play, and open the Python console.
- [ ] On an Apple Silicon Mac and an Intel Mac: the same checks after the first-open Gatekeeper bypass.
- [ ] On Rocky 9 and on Ubuntu 22.04 or later: extract to a path containing a space, then run the same checks.
- [ ] Clear `prerelease` in the workflow and commit.

## Risks

- **A cold build exceeds 6 hours.** This is most likely on Windows (ffmpeg, OIIO, python3) and Intel macOS. Mitigation: re-run the job, because vcpkg uploads each finished port to NuGet. If one port alone exceeds the limit, stop and ask the user (self-hosted runner, or a separate deps job).
- **Linux relocation** (Task 5): Qt's `xcb` platform plugin needs system X11/xcb libraries, and the embedded Python's `PYTHONHOME` logic (upstream fixed it on 2026-11-20 in `00721d9a`) may still assume a fixed prefix. Each fix is either a launcher variable or a build-time patch.
- **Install and packaging have never run in CI on any OS.** Upstream CI stops at `cmake --build`, and none of the Windows `package`/`portable` targets, the macOS `install` (macdeployqt and `macos_finalise_bundle.py`) or the Linux install has run under CI's `-DVCPKG_MANIFEST_INSTALL=OFF -DVCPKG_INSTALLED_DIR=<repo>/vcpkg_installed`. The applocal-deps step, windeployqt and the ffmpeg copy (`${VCPKG_INSTALLED_DIR}/<triplet>/tools/ffmpeg`) all read that directory, so a problem should show up in stage 1.
- **Upstream changes to `ci/` scripts.** Patch 0001 may go stale. `prepare` catches this within minutes.
- **The NuGet feed is per owner.** The fork starts with an empty cache and cannot read ASWF's feed through `GITHUB_TOKEN`.
- **`macos-15-intel` retires around August 2027.** Once that happens, the Intel package needs a self-hosted Mac.
