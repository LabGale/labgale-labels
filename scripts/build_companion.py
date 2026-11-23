"""Build the shared wheel and optionally the independent native companion."""

import argparse
import importlib.util
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheel-only", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--wheel-dir", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    dist = root / "dist"
    output_dir = (args.output_dir or dist).resolve()
    wheel_dir = (args.wheel_dir or dist / "wheels").resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    wheel_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-deps",
            str(root),
            "--wheel-dir",
            str(wheel_dir),
        ],
        check=True,
        cwd=root,
    )
    if args.wheel_only:
        return
    if importlib.util.find_spec("flet_cli") is None:
        raise SystemExit(
            "Dipendenze di build Labels mancanti: "
            "installare il progetto con l'extra 'build' nell'ambiente Labels."
        )
    platforms = {"darwin": "macos", "win32": "windows", "linux": "linux"}
    platform = platforms.get(sys.platform)
    if platform is None:
        raise SystemExit(f"Sistema non supportato: {sys.platform}")
    with tempfile.TemporaryDirectory(prefix="labgale-labels-build-") as temp_dir:
        project = Path(temp_dir) / "project"
        project.mkdir()
        shutil.copy2(root / "pyproject.toml", project)
        shutil.copytree(
            root / "src", project / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
        )
        build_output = Path(temp_dir) / "output"
        command = [
            sys.executable,
            "-m",
            "flet.cli",
            "build",
            platform,
            str(project),
            "-o",
            str(build_output),
            "--yes",
        ]
        subprocess.run(command, check=True, cwd=project)
        if platform == "macos":
            app = build_output / "LabGale Labels.app"
            executable_dir = app / "Contents" / "MacOS"
            if not (executable_dir / "LabGale Labels").is_file():
                raise SystemExit("Eseguibile macOS di Labels non trovato nella build Flet.")
            artifacts = [app]
        else:
            executable = build_output / (
                "labgale-labels.exe" if platform == "windows" else "labgale-labels"
            )
            if not executable.is_file():
                raise SystemExit(f"Eseguibile Labels non trovato: {executable}")
            (build_output / ".labgale-flet-build").touch()
            artifact = build_output.rename(build_output.parent / "labgale-labels")
            artifacts = [artifact]
        for artifact in artifacts:
            target = output_dir / artifact.name
            if target.exists():
                raise SystemExit(f"Artefatto già esistente: {target}. Spostarlo prima della build.")
        for artifact in artifacts:
            shutil.move(str(artifact), str(output_dir / artifact.name))


if __name__ == "__main__":
    main()
