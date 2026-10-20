"""Launcher logic that does not need a network or a real environment."""
import json
import urllib.error
from pathlib import Path

import pytest

import calins_gui.launch_calins_gui as launcher

SHA_A, SHA_B = "a" * 40, "b" * 40


def test_ref_from_environment(monkeypatch):
    monkeypatch.setenv("CALINS_REF", "v1.2.3")
    assert launcher.read_calins_ref() == "v1.2.3"


def test_ref_from_file_ignores_comments(monkeypatch, tmp_path):
    ref_file = tmp_path / "calins_ref.txt"
    ref_file.write_text("# comment\n\nmy-branch  # inline comment\n", encoding="utf-8")
    monkeypatch.delenv("CALINS_REF", raising=False)
    monkeypatch.setattr(launcher, "CALINS_REF_FILE", ref_file)
    assert launcher.read_calins_ref() == "my-branch"


def test_ref_defaults_to_main(monkeypatch, tmp_path):
    monkeypatch.delenv("CALINS_REF", raising=False)
    monkeypatch.setattr(launcher, "CALINS_REF_FILE", tmp_path / "missing.txt")
    assert launcher.read_calins_ref() == "main"


def test_invalid_ref_is_rejected(monkeypatch):
    monkeypatch.setenv("CALINS_REF", "main; rm -rf /")
    with pytest.raises(launcher.LauncherError):
        launcher.read_calins_ref()


def test_pinned_commit_needs_no_network(monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("the network must not be used for a full commit hash")

    monkeypatch.setattr(launcher.urllib.request, "urlopen", no_network)
    assert launcher.resolve_commit(SHA_A.upper()) == SHA_A


def test_unreachable_github_gives_none(monkeypatch):
    def unreachable(*args, **kwargs):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(launcher.urllib.request, "urlopen", unreachable)
    assert launcher.resolve_commit("main") is None


@pytest.fixture
def fake_environment(monkeypatch, tmp_path):
    """Point the launcher at a temporary project: no local CALINS checkout, a stamp file, a pyproject file."""
    venv_dir = tmp_path / ".venv"
    venv_dir.mkdir()
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text("[project]\nname='x'\n", encoding="utf-8")
    monkeypatch.setattr(launcher, "STAMP_FILE", venv_dir / "stamp.json")
    monkeypatch.setattr(launcher, "GUI_PROJECT_FILE", pyproject)
    monkeypatch.setattr(launcher, "LOCAL_CALINS_DIR", tmp_path / "calins_repo")
    monkeypatch.setattr(launcher, "PROJECT_ROOT", tmp_path)
    monkeypatch.setenv("CALINS_REF", "main")
    calls = []
    monkeypatch.setattr(launcher, "run_pip", lambda python, *arguments: calls.append(arguments))
    return calls


def write_stamp(commit):
    launcher.save_stamp({"pip": True, "calins": f"git:{commit}", "gui": launcher.gui_dependencies_hash()})


def test_nothing_is_installed_when_everything_is_up_to_date(monkeypatch, fake_environment):
    write_stamp(SHA_A)
    monkeypatch.setattr(launcher, "resolve_commit", lambda ref: SHA_A)
    launcher.sync_dependencies(Path("python"), no_update=False)
    assert fake_environment == []


def test_new_calins_commit_triggers_an_upgrade(monkeypatch, fake_environment):
    write_stamp(SHA_A)
    monkeypatch.setattr(launcher, "resolve_commit", lambda ref: SHA_B)
    launcher.sync_dependencies(Path("python"), no_update=False)
    assert len(fake_environment) == 1
    assert f"archive/{SHA_B}.zip" in fake_environment[0][-1]
    assert json.loads(launcher.STAMP_FILE.read_text())["calins"] == f"git:{SHA_B}"


def test_offline_with_existing_install_keeps_going(monkeypatch, fake_environment):
    write_stamp(SHA_A)
    monkeypatch.setattr(launcher, "resolve_commit", lambda ref: None)
    launcher.sync_dependencies(Path("python"), no_update=False)
    assert fake_environment == []


def test_offline_first_install_is_an_explicit_error(monkeypatch, fake_environment):
    launcher.save_stamp({"pip": True})
    monkeypatch.setattr(launcher, "resolve_commit", lambda ref: None)
    with pytest.raises(launcher.LauncherError):
        launcher.sync_dependencies(Path("python"), no_update=False)


def test_changed_gui_dependencies_are_reinstalled(monkeypatch, fake_environment):
    launcher.save_stamp({"pip": True, "calins": f"git:{SHA_A}", "gui": "outdated-hash"})
    monkeypatch.setattr(launcher, "resolve_commit", lambda ref: SHA_A)
    launcher.sync_dependencies(Path("python"), no_update=True)
    assert len(fake_environment) == 1 and "--editable" in fake_environment[0]
