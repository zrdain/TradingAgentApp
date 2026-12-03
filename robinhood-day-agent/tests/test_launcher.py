import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


def shell_project(tmp_path):
    project = tmp_path / "agent project"
    project.mkdir()
    shutil.copyfile(ROOT / "run.sh", project / "run.sh")

    tools = tmp_path / "tools"
    tools.mkdir()
    uname = tools / "uname"
    uname.write_text('#!/bin/sh\nprintf called > "$UNAME_CALLED"\nexit 1\n')
    uname.chmod(0o755)
    env = os.environ.copy()
    env.update({
        "PATH": f"{tools}{os.pathsep}{env.get('PATH', '')}",
        "UNAME_CALLED": str(tmp_path / "uname_called"),
        "VIRTUAL_ENV": "old-venv",
        "PYTHONHOME": "old-python-home",
        "PYTHONDONTWRITEBYTECODE": "0",
    })
    return project, env


def stub_interpreter(project, layout):
    directory = project / ".venv" / layout
    directory.mkdir(parents=True)
    name = "python.exe" if layout == "Scripts" else "python"
    interpreter = directory / name
    interpreter.write_text(
        "#!/bin/sh\n"
        f"printf 'interpreter={layout}\\n'\n"
        "printf 'cwd=%s\\n' \"$PWD\"\n"
        "printf 'venv=%s\\n' \"$VIRTUAL_ENV\"\n"
        "printf 'path=%s\\n' \"$PATH\"\n"
        "printf 'bytecode=%s\\n' \"$PYTHONDONTWRITEBYTECODE\"\n"
        "printf 'pythonhome=%s\\n' \"${PYTHONHOME-unset}\"\n"
        "printf 'arg=%s\\n' \"$@\"\n"
        "exit 37\n"
    )
    interpreter.chmod(0o755)


@pytest.mark.skipif(os.name == "nt", reason="requires a POSIX shell")
def test_mac_launcher_uses_its_environment_and_forwards_arguments(tmp_path):
    project, env = shell_project(tmp_path)
    stub_interpreter(project, "bin")
    stub_interpreter(project, "Scripts")
    args = ["run", "--paper", "two words", "literal;$*", ""]

    result = subprocess.run(
        ["/bin/bash", str(project / "run.sh"), *args],
        cwd=tmp_path, env=env, capture_output=True, text=True,
    )

    assert result.returncode == 37
    lines = result.stdout.splitlines()
    assert lines[:3] == [
        "interpreter=bin",
        f"cwd={project.resolve()}",
        f"venv={project.resolve() / '.venv'}",
    ]
    assert lines[3].startswith(f"path={project.resolve() / '.venv' / 'bin'}:")
    assert lines[4:] == [
        "bytecode=1",
        "pythonhome=unset",
        "arg=main.py",
        *[f"arg={arg}" for arg in args],
    ]
    assert not (tmp_path / "uname_called").exists()


@pytest.mark.skipif(os.name == "nt", reason="requires a POSIX shell")
@pytest.mark.parametrize("windows_venv_exists", [False, True])
def test_mac_launcher_does_not_fall_back_to_another_interpreter(tmp_path, windows_venv_exists):
    project, env = shell_project(tmp_path)
    if windows_venv_exists:
        stub_interpreter(project, "Scripts")

    result = subprocess.run(
        ["/bin/bash", str(project / "run.sh"), "run", "--paper"],
        cwd=tmp_path, env=env, capture_output=True, text=True,
    )

    assert result.returncode != 0
    assert not result.stdout
    assert "Virtual environment interpreter not found or not executable" in result.stderr
    assert "bin/python" in result.stderr
    assert "README.md" in result.stderr
    assert not (tmp_path / "uname_called").exists()


def test_eastern_timezone_available_without_system_timezone_database():
    env = os.environ.copy()
    env["PYTHONTZPATH"] = ""
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    result = subprocess.run(
        [sys.executable, "-c", "from zoneinfo import ZoneInfo; print(ZoneInfo('America/New_York').key)"],
        env=env, capture_output=True, text=True,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "America/New_York"


def run_windows_batch(project, args, cwd, env=None):
    command = subprocess.list2cmdline([str(project / "run.bat"), *args])
    return subprocess.run(command, shell=True, cwd=cwd, env=env, capture_output=True, text=True)


@pytest.mark.skipif(os.name != "nt", reason="requires Windows cmd.exe")
def test_windows_launcher_uses_local_environment_and_forwards_arguments(tmp_path):
    project = tmp_path / "agent project"
    project.mkdir()
    shutil.copyfile(ROOT / "run.bat", project / "run.bat")
    subprocess.run(
        [sys.executable, "-m", "venv", "--without-pip", ".venv"],
        cwd=project, check=True, capture_output=True, text=True,
    )
    (project / "main.py").write_text(
        "import json, os, sys\n"
        "print(json.dumps({'args': sys.argv[1:], 'cwd': os.getcwd(), "
        "'venv': os.environ.get('VIRTUAL_ENV'), 'prefix': sys.prefix, "
        "'path': os.environ['PATH'].split(os.pathsep)[0], "
        "'bytecode': os.environ.get('PYTHONDONTWRITEBYTECODE'), "
        "'pythonhome': os.environ.get('PYTHONHOME')}))\n"
        "sys.exit(37)\n"
    )
    env = os.environ.copy()
    env.update({
        "VIRTUAL_ENV": "old-venv",
        "PYTHONHOME": "old-python-home",
        "PYTHONDONTWRITEBYTECODE": "0",
    })
    args = ["run", "--paper", "two words", "literal;$*", ""]

    result = run_windows_batch(project, args, tmp_path, env)

    assert result.returncode == 37
    data = json.loads(result.stdout)
    assert data["args"] == args
    assert Path(data["cwd"]).resolve() == project.resolve()
    assert Path(data["venv"]).resolve() == (project / ".venv").resolve()
    assert Path(data["prefix"]).resolve() == (project / ".venv").resolve()
    assert Path(data["path"]).resolve() == (project / ".venv" / "Scripts").resolve()
    assert data["bytecode"] == "1"
    assert data["pythonhome"] is None


@pytest.mark.skipif(os.name != "nt", reason="requires Windows cmd.exe")
@pytest.mark.parametrize("posix_venv_exists", [False, True])
def test_windows_launcher_requires_a_local_environment(tmp_path, posix_venv_exists):
    project = tmp_path / "agent project"
    project.mkdir()
    shutil.copyfile(ROOT / "run.bat", project / "run.bat")
    if posix_venv_exists:
        bin_dir = project / ".venv" / "bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "python").write_text("not a Windows interpreter")

    result = run_windows_batch(project, ["run", "--paper"], tmp_path)

    assert result.returncode != 0
    assert "Virtual environment interpreter not found" in result.stderr
    assert "README.md" in result.stderr
