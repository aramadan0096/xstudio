import pytest

from release_meta import compute_version, main, render_notes, xstudio_version

CMAKE = 'set(XSTUDIO_GLOBAL_VERSION "1.4.0" CACHE STRING "Version string")\n'


def test_xstudio_version():
    assert xstudio_version(CMAKE) == "1.4.0"


def test_missing_version_raises():
    with pytest.raises(ValueError):
        xstudio_version("project(x)")


def test_tag_version():
    assert compute_version("tag", "studio-v1.4.0-1", "a" * 40, "1.4.0") == "v1.4.0-1"


def test_dispatch_version():
    sha = "1a2b3c4d5e" + "0" * 30
    assert compute_version("branch", "studio/develop", sha, "1.4.0") == "1.4.0-dev-1a2b3c4"


def test_tag_version_mismatch_fails():
    with pytest.raises(ValueError, match=r"1\.4\.1.*1\.4\.0"):
        compute_version("tag", "studio-v1.4.1-1", "a" * 40, "1.4.0")


@pytest.mark.parametrize("tag", ["studio-1.4.0-1", "studio-v1.4.0", "v1.4.0", "studio-v1.4-1", "studio-v1.4.0-1\n"])
def test_malformed_tag_fails(tag):
    with pytest.raises(ValueError):
        compute_version("tag", tag, "a" * 40, "1.4.0")


def test_notes_contents():
    n = render_notes("v1.4.0-1", "1.4.0", "f" * 40, "6.8.3", ["0001-macos-ci-arch-overrides.patch"])
    for s in [
        "v1.4.0-1", "1.4.0", "develop", "f" * 40, "Qt 6.8.3", "0001-macos-ci-arch-overrides.patch",
        "xattr -dr com.apple.quarantine", "More info", "Run anyway", "Rocky", "glibc 2.34",
        "ad-hoc signed", "xSTUDIO-v1.4.0-1-linux-x86_64-rocky9.tar.gz",
    ]:
        assert s in n


def test_notes_no_patches():
    assert "Build-time patches: none" in render_notes("v", "1.4.0", "s", "6.8.3", [])


def test_cli_version_writes_github_output(tmp_path, monkeypatch):
    out = tmp_path / "out"
    cm = tmp_path / "CMakeLists.txt"
    cm.write_text(CMAKE)
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    rc = main(["version", "--ref-type", "tag", "--ref-name", "studio-v1.4.0-2",
               "--sha", "a" * 40, "--cmakelists", str(cm)])
    assert rc == 0
    text = out.read_text()
    assert "version=v1.4.0-2\n" in text and "upstream_version=1.4.0\n" in text


def test_cli_version_bad_tag_exits_1(tmp_path, capsys):
    cm = tmp_path / "CMakeLists.txt"
    cm.write_text(CMAKE)
    rc = main(["version", "--ref-type", "tag", "--ref-name", "studio-v9.9.9-1",
               "--sha", "a" * 40, "--cmakelists", str(cm)])
    assert rc == 1 and "9.9.9" in capsys.readouterr().out


def test_cli_notes_lists_sorted_patches(tmp_path):
    pd = tmp_path / "patches"
    pd.mkdir()
    (pd / "0002-b.patch").write_text("")
    (pd / "0001-a.patch").write_text("")
    (pd / ".gitkeep").write_text("")
    out = tmp_path / "notes.md"
    rc = main(["notes", "--version", "v1.4.0-1", "--upstream-version", "1.4.0", "--sha", "f" * 40,
               "--qt-version", "6.8.3", "--patch-dir", str(pd), "--out", str(out)])
    text = out.read_text()
    assert rc == 0 and text.index("0001-a.patch") < text.index("0002-b.patch") and ".gitkeep" not in text
    assert "Qt 6.8.3" in text
