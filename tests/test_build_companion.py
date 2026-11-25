import runpy
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_companion.py"


@pytest.mark.parametrize("existing", [False, True])
def test_build_uses_isolated_workdir_and_preserves_existing_artifacts(
    monkeypatch, tmp_path, existing
):
    output = tmp_path / "output"
    output.mkdir()
    existing_app = output / "LabGale Labels.app"
    if existing:
        existing_app.mkdir()
        (existing_app / "keep").write_text("keep")
    calls = []

    def run(command, *, check, cwd):
        calls.append((command, cwd))
        if command[1:4] == ["-m", "flet.cli", "build"]:
            config = tomllib.loads((cwd / "pyproject.toml").read_text())
            app_path = cwd / config["tool"]["flet"]["app"]["path"]
            assert (app_path / "assets" / "icon.png").is_file()
            destination = Path(command[command.index("-o") + 1])
            executable = destination / "LabGale Labels.app/Contents/MacOS/LabGale Labels"
            executable.parent.mkdir(parents=True)
            executable.touch()

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr("importlib.util.find_spec", lambda name: object())
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(
        sys,
        "argv",
        [str(SCRIPT), "--output-dir", str(output), "--wheel-dir", str(tmp_path / "wheels")],
    )
    if existing:
        with pytest.raises(SystemExit, match="Artefatto già esistente"):
            runpy.run_path(str(SCRIPT), run_name="__main__")
        assert (existing_app / "keep").read_text() == "keep"
    else:
        runpy.run_path(str(SCRIPT), run_name="__main__")
        assert existing_app.is_dir()
    assert calls[1][0][4] == "macos"
    assert calls[1][1] != SCRIPT.parents[1]
    assert not calls[1][1].exists()


@pytest.mark.parametrize(
    ("platform", "target", "executable"),
    [("win32", "windows", "labgale-labels.exe"), ("linux", "linux", "labgale-labels")],
)
def test_build_keeps_complete_desktop_bundle(monkeypatch, tmp_path, platform, target, executable):
    output = tmp_path / "output"
    commands = []

    def run(command, *, check, cwd):
        commands.append(command)
        if command[1:4] == ["-m", "flet.cli", "build"]:
            destination = Path(command[command.index("-o") + 1])
            destination.mkdir()
            (destination / executable).touch()
            (destination / "data").mkdir()

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr("importlib.util.find_spec", lambda name: object())
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(
        sys,
        "argv",
        [str(SCRIPT), "--output-dir", str(output), "--wheel-dir", str(tmp_path / "wheels")],
    )
    runpy.run_path(str(SCRIPT), run_name="__main__")
    bundle = output / "labgale-labels"
    assert commands[1][4] == target
    assert (bundle / executable).is_file()
    assert (bundle / "data").is_dir()
    assert (bundle / ".labgale-flet-build").is_file()
