# Studio release builds

The `Studio Release Builds` workflow (`.github/workflows/release-builds.yml`) builds xSTUDIO from
upstream's `develop` branch and produces five packages:

| Package | Runner | Runs on |
|---|---|---|
| `xSTUDIO-<version>-windows-x86_64-setup.exe` | `windows-2022` | Windows 10+ |
| `xSTUDIO-<version>-windows-x86_64-portable.zip` | `windows-2022` | Windows 10+ |
| `xSTUDIO-<version>-macos-arm64.dmg` | `macos-15` | macOS 12+ (Apple Silicon) |
| `xSTUDIO-<version>-macos-x86_64.dmg` | `macos-15-intel` | macOS 12+ (Intel) |
| `xSTUDIO-<version>-linux-x86_64-rocky9.tar.gz` | `ubuntu-latest` + upstream's `rocky9` toolchain image | glibc 2.34+ (Rocky/RHEL 9, Ubuntu 22.04+) |

The workflow calls upstream's own CI scripts (`ci/{windows,macos,linux}/scripts/*`) and composite
actions (`bootstrap-vcpkg`, `setup-nuget-credentials`) unchanged. It then runs the install and
packaging steps that upstream CI never runs. Plan: `docs/superpowers/plans/2026-12-11-release-builds.md`.

## Branches

- `studio/develop` is the fork's **default branch**. It is upstream `develop` plus new files only:
  the workflow, `.github/release/*` and the plan. It must never contain edits to upstream files.
  It is the default branch because manual runs and the caches that tag runs restore only work
  from the default branch.
- Remotes: `origin` is the studio fork (`aramadan0096/xstudio`) and `upstream` is the AcademySoftwareFoundation repo.
  Never push to `upstream`.
- Upstream's `build.yml` does not run on `studio/develop` pushes, because it only triggers on the
  `main` and `develop` branches and on pull requests. `clang-format-check.yml` runs on every push,
  including tags. A red clang-format check on this branch comes from upstream's code, not from
  the release files.

## Cutting a release

1. On `studio/develop`, start a manual run (Actions › Studio Release Builds › Run workflow). It
   builds all five packages as workflow artifacts (`pkg-*`) and publishes nothing. It also fills
   the NuGet dependency cache that the tag build will reuse.
2. When it's green, tag and push:

   ```sh
   git tag studio-v<X.Y.Z>-<n>      # e.g. studio-v1.4.0-1; X.Y.Z must match CMakeLists.txt
   git push origin studio-v<X.Y.Z>-<n>
   ```

   `X.Y.Z` is `XSTUDIO_GLOBAL_VERSION` in the tagged `CMakeLists.txt`, and `<n>` counts studio
   rebuilds of the same upstream version. Any tag starting with `studio-` starts the workflow. The
   `prepare` job rejects it within minutes if it's malformed (e.g. `studio-1.4.0-1`, missing the
   `v`), or if its version doesn't match `CMakeLists.txt`. Delete a rejected tag with
   `git push origin :refs/tags/<tag>`.
3. The tag run publishes a GitHub pre-release with the five packages, `SHA256SUMS.txt` and
   generated notes. Re-running it replaces the assets. The release is marked pre-release until
   the packages are accepted on real machines.

   Anyone with write access can push a `studio-v*` tag and publish a public release. Add a
   repository tag ruleset restricting creation of `studio-v*` tags (Settings › Rules › Rulesets).

## Syncing with upstream

```sh
git fetch upstream
git checkout studio/develop
git rebase upstream/develop
git push --force-with-lease origin studio/develop
```

Then do a manual run before tagging. A build-time patch that no longer applies fails the
`prepare` job within minutes (`test_build_patches.py`) and names the patch. If upstream changes a
`ci/` script so that a patch no longer applies, refresh the patch. When upstream ships a change
that a patch carries, delete that patch.

## Caches

- **vcpkg (NuGet on GitHub Packages).** Each port is stored under its vcpkg ABI hash, which
  covers the port version, its features, the triplet, the compiler and its dependencies. A
  changed input produces a new hash, so the feed never goes stale and never needs deleting. The
  feed belongs to the fork's owner and starts empty: the first run is a cold build of every port.
  A job that hits the 6 h limit can be re-run, because each finished port has already been pushed.
- **Qt SDK (`actions/cache`).** The keys are `qt-<version>-win-msvc2022_64-imageformats-pdf` and
  `qt-<version>-mac-clang64-imageformats-pdf-<arch>`. The version comes from
  `ci/<os>/versions.env`, so a Qt upgrade upstream starts a fresh cache by itself. On Linux, Qt
  lives in the toolchain image, which is tagged by a hash of its inputs.
- **No sccache.** Release builds compile from scratch. On Linux the sccache binary is installed
  only because `run-build-container.sh build` requires it. Its cache is never restored or saved.

## Adding a build-time patch

Upstream files (`cmake/`, `src/`, `ci/`, `scripts/`, `CMakeLists.txt`, `CMakePresets.json`,
`vcpkg.json` and upstream's own workflows and actions) are never edited in git. A change to
upstream code ships as a patch, applied right after checkout in every build job:

1. Make the change in a scratch checkout of `studio/develop`.
2. Run `git diff > .github/release/patches/NNNN-short-reason.patch`. Patches apply in name order.
3. Start the patch file with a comment saying why it exists. `git apply` ignores text before the
   first `diff --git` line.
4. Revert the scratch change and commit only the patch. `test_build_patches.py` checks that every
   patch applies to the tree.

Patch `0001-macos-ci-arch-overrides.patch` lets the macOS CI scripts take `VCPKG_TARGET_TRIPLET`
and `CMAKE_PRESET` from the environment, which the Intel build needs (`x64-osx`,
`MacOSIntelNinjaRelease`).

The next eight fix bugs that also break upstream's own develop CI (run 47855497478). Delete
each one when upstream ships the fix:

- `0002-macos-empty-launcher-args.patch`: the macOS build script fails under bash 3.2 when no
  compiler launcher (sccache) is set.
- `0003-linux-qt-aqt-arch.patch`: from Qt 6.7 the Linux arch for aqt is `linux_gcc_64`, not
  `gcc_64`.
- `0004-otio-windows-export-all-symbols.patch`: OpenTimelineIO 0.18.1 does not export some
  symbols from its Windows DLLs, so `timeline.dll` fails to link.
- `0005-rocky9-python312-for-vcpkg.patch`: vcpkg's meson needs Python 3.10 or later; Rocky 9's
  system `python3` is 3.9.
- `0006-windows-python-install-from-vcpkg-installed-dir.patch`: the Windows install rule for the
  embedded Python hardcodes `build/vcpkg_installed`; CI installs vcpkg into `vcpkg_installed`.
- `0007-nuget-skip-brew-when-mono-present.patch`: Homebrew has no Intel macOS bottles, so
  `brew install mono` compiles for hours. The Intel job installs Mono's universal `.pkg` first
  (pinned by sha256); this patch makes the action use it.
- `0008-rocky9-autoconf-272.patch`: vcpkg's Python 3.13 needs autoconf 2.71 or later; Rocky 9
  ships 2.69, so the image builds 2.72 into `/usr/local`.
- `0009-x64-osx-openssl-no-asm.patch`: OpenSSL's x86_64 assembly breaks the Intel macOS link
  (`_OPENSSL_cpuid_setup does not have address`); build it with `no-asm` on `x64-osx`.

## Installing (for artists)

**Windows:** run `xSTUDIO-<version>-windows-x86_64-setup.exe`. Alternatively, unzip the portable
zip anywhere and run `xstudio.bat` (or `bin\xstudio.exe`). Neither is code-signed: if SmartScreen
warns, click More info › Run anyway.

**macOS:** open the `.dmg` and drag xSTUDIO to Applications. The app is only ad-hoc signed, so the
first launch needs right-click › Open (then Open again). Alternatively run:

```sh
xattr -dr com.apple.quarantine /Applications/xSTUDIO.app
```

**Linux:** install the system libraries, extract the tarball anywhere (paths with spaces work),
and run `bin/xstudio`:

```sh
sudo dnf install -y python3 mesa-libGL mesa-libEGL libglvnd-glx libxkbcommon libxkbcommon-x11 fontconfig freetype alsa-lib pulseaudio-libs libX11 libxcb xcb-util-wm xcb-util-image xcb-util-keysyms xcb-util-renderutil xcb-util-cursor libglvnd-opengl libatomic libwayland-cursor libwayland-egl
tar -xzf xSTUDIO-<version>-linux-x86_64-rocky9.tar.gz
./xSTUDIO-<version>/bin/xstudio
```

This list is `LINUX_RUNTIME_PACKAGES` in `verify_linux.py`, and the release's verify container
installs exactly this list. On Ubuntu and Debian, install the equivalent packages with `apt`.
The launcher sets every path from its own location, so a symlink to it (for example from
`/usr/local/bin/xstudio`) also works.

The tarball does not register xSTUDIO with the desktop. Upstream's `xstudio_desktop_integration`
is left out because it points the menu entry at a DNEG path. To add a menu entry, do this
once by hand:

```sh
mkdir -p ~/.local/share/applications
cat > ~/.local/share/applications/xstudio.desktop <<EOF
[Desktop Entry]
Type=Application
Name=xSTUDIO
Exec="$PWD/xSTUDIO-<version>/bin/xstudio" %U
Terminal=false
Categories=AudioVideo;Player;
EOF
```

## Known limits

- Install and packaging (Windows `package`/`portable`, macOS `install`, the Linux bundle) have
  never run in upstream CI. The Linux bundle layout in `package-linux.sh` is unverified until the
  first run. The `verify-linux-x86_64` and `verify-macos-<arch>` checks fail the build on any offense.
- macOS: Qt 6.8 needs macOS 12 or later. The workflow sets no deployment-target floor:
  `verify_macos.py` only records each binary's `minos`. Apps are ad-hoc signed and not notarized.
- `macos-15-intel` is GitHub's last Intel runner, supported until about August 2027. After that,
  the Intel package needs a self-hosted Intel Mac.
- Linux: one baseline, Rocky 9 (glibc 2.34). There is no Ubuntu-specific package.
- Windows packages are not code-signed.
- The public packages use vcpkg's ffmpeg as upstream's `vcpkg.json` configures it, including the
  GPL features (x264, x265).
- Build durations are still to be recorded after the first stage-1 run.

## Local development

```sh
python -m venv .venv && .venv/bin/pip install -r .github/release/requirements-test.txt
.venv/bin/python -m pytest .github/release/tests -q
.venv/bin/actionlint .github/workflows/release-builds.yml
.venv/bin/shellcheck .github/release/*.sh
```

Put the venv's `bin` (`Scripts` on Windows) on `PATH` before running `actionlint`. Otherwise it
skips the shellcheck pass over the workflow's `run:` blocks, which the `prepare` job does run.
