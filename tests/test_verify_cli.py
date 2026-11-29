"""verify.py command-line behaviour: usage and missing-file errors exit 2 (1 is reserved for flash frames)."""
import os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*args):
    return subprocess.run([sys.executable, os.path.join(ROOT, "verify.py"), *args],
                          capture_output=True, text=True, cwd=ROOT)


def test_no_arguments_prints_usage_and_exits_2():
    r = run()
    assert r.returncode == 2
    assert "Exit code" in r.stdout


def test_help_exits_0():
    r = run("--help")
    assert r.returncode == 0
    assert "Exit code" in r.stdout


def test_missing_clip_exits_2_with_message(tmp_path):
    r = run(str(tmp_path / "Nope.mp4"))
    assert r.returncode == 2
    assert "finished clip not found" in r.stderr


def test_missing_analysis_exits_2_with_message(tmp_path):
    (tmp_path / "Show_9x16.mp4").write_bytes(b"")
    r = run(str(tmp_path / "Show.mp4"))
    assert r.returncode == 2
    assert "analysis not found" in r.stderr
