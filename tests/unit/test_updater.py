"""The self-updater: version comparison, safe unzip, and a backed-up install."""

import subprocess
import zipfile
from unittest.mock import patch
from pathlib import Path

import pytest

from pikaraoke.lib import updater


def test_parse_and_compare_versions():
    assert updater.parse_version("v1.2.3") == (1, 2, 3)
    assert updater.parse_version("1.0.0-beta") == (1, 0, 0)
    assert updater.parse_version("nada") is None
    assert updater.compare_versions("1.0.0", "1.0.1") == -1
    assert updater.compare_versions("1.2.0", "v1.2.0") == 0
    assert updater.compare_versions("2.0.0", "1.9.9") == 1
    assert updater.compare_versions("1.10.0", "1.9.0") == 1
    assert updater.compare_versions("x", "1.0.0") is None


def test_safe_url_only_allows_https_github_hosts():
    assert updater._safe_url("https://github.com/o/r/releases/download/v1/a.zip")
    assert updater._safe_url("https://api.github.com/repos/o/r/zipball/v1")
    assert not updater._safe_url("http://github.com/o/r/a.zip")
    assert not updater._safe_url("https://evil.example.com/a.zip")


def test_extract_refuses_paths_that_escape(tmp_path: Path):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../escape.txt", "x")
    with pytest.raises(RuntimeError):
        updater._extract(bad, tmp_path / "out")


def test_extract_strips_single_top_folder(tmp_path: Path):
    good = tmp_path / "good.zip"
    with zipfile.ZipFile(good, "w") as z:
        z.writestr("repo-abc/pikaraoke/version.py", '__version__ = "1.2.3"\n')
    top = updater._extract(good, tmp_path / "out")
    assert top == "repo-abc"
    assert updater._read_version(tmp_path / "out" / top / "pikaraoke" / "version.py") == "1.2.3"


def test_install_files_backs_up_and_protects_songs(tmp_path: Path):
    root = tmp_path / "root"
    new = tmp_path / "new"
    (root / "pikaraoke").mkdir(parents=True)
    (root / "musicas").mkdir()
    (root / "pikaraoke" / "a.py").write_text("old")
    (root / "musicas" / "song.mp4").write_text("keep")
    (new / "pikaraoke").mkdir(parents=True)
    (new / "musicas").mkdir()
    (new / "pikaraoke" / "a.py").write_text("new")
    (new / "pikaraoke" / "b.py").write_text("added")
    (new / "musicas" / "song.mp4").write_text("overwritten?")

    updater._install_files(root, new)

    assert (root / "pikaraoke" / "a.py").read_text() == "new"
    assert (root / "pikaraoke" / "b.py").read_text() == "added"
    assert (root / "musicas" / "song.mp4").read_text() == "keep"
    backup = root / ".update_backup" / updater.__version__ / "pikaraoke" / "a.py"
    assert backup.read_text() == "old"


def test_dependencies_are_installed_without_reinstalling_the_running_project(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "x"\nversion = "1"\ndependencies = ["Flask>=3", "psutil>=7"]\n'
    )
    done = subprocess.CompletedProcess([], 0, stdout="", stderr="")
    with patch.object(updater, "_find_uv", return_value="uv"), patch.object(
        updater.subprocess, "run", return_value=done
    ) as run:
        updater._install_dependencies(tmp_path)

    cmd = run.call_args.args[0]
    assert cmd[-2:] == ["Flask>=3", "psutil>=7"]
    assert "-e" not in cmd


def _fake_install(tmp_path: Path) -> Path:
    launcher = tmp_path / "build_scripts" / "install"
    launcher.mkdir(parents=True)
    (launcher / "PalcoLivre.vbs").write_text("")
    return tmp_path


def test_relaunch_goes_through_the_hidden_launcher_and_ends_the_old_run(tmp_path):
    root = _fake_install(tmp_path)
    with patch.object(updater, "install_root", return_value=root), patch.object(
        updater.sys, "platform", "win32"
    ):
        cmd = updater.relaunch_command()

    assert cmd[0].lower().endswith("wscript.exe")
    assert "//B" in cmd
    assert cmd[-2].endswith("PalcoLivre.vbs")
    assert cmd[-1] == "--fresh"


def test_relaunch_without_a_launcher_runs_the_entry_point(tmp_path):
    with patch.object(updater, "install_root", return_value=tmp_path), patch.object(
        updater.sys, "platform", "linux"
    ):
        cmd = updater.relaunch_command()

    assert cmd[1] == "-c"
    assert "pikaraoke.cli" in cmd[2]


def test_installed_update_restarts_the_app_by_itself(tmp_path):
    root = tmp_path / "root"
    (root / "pikaraoke").mkdir(parents=True)
    (root / "pyproject.toml").write_text("")
    zip_path = tmp_path / "rel.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr("PalcoLivre-9.9.9/pikaraoke/version.py", '__version__ = "9.9.9"\n')
        z.writestr("PalcoLivre-9.9.9/pyproject.toml", "")
    on_installed = patch.object(updater, "_download", side_effect=lambda url, dest: dest.write_bytes(zip_path.read_bytes()))
    restarted: list[bool] = []

    with on_installed:
        updater._run_update(root, "https://github.com/x.zip", "9.9.9", lambda: restarted.append(True))

    assert restarted == [True]
    assert updater.get_state()["phase"] == "restarting"
    assert (root / "pikaraoke" / "version.py").read_text().strip() == '__version__ = "9.9.9"'
