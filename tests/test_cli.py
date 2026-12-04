import subprocess
import sys

COMMANDS = ["mark", "check", "say", "words", "render", "layouts", "doctor"]


def run(*args, **kw):
    return subprocess.run([sys.executable, "-m", "maskot", *args], capture_output=True, text=True, **kw)


def test_help_lists_all_commands():
    r = run("--help")
    assert r.returncode == 0
    for cmd in COMMANDS:
        assert cmd in r.stdout


def test_version():
    r = run("--version")
    assert r.returncode == 0
    assert "0.1.0" in r.stdout
