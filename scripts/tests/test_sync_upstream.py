import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "sync-upstream.py"

LINES = "".join(f"line {i}\n" for i in range(1, 11))


@pytest.fixture
def repo(tmp_path):
    # 저장소 구조: scripts/, skills/demo/, upstream/demo/, 그리고 업스트림 원본 src/
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts" / SCRIPT.name)
    for d in ("skills/demo", "upstream/demo", "src"):
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "SKILL.md").write_text(LINES)
        (tmp_path / d / "gone.py").write_text("old\n")
    return tmp_path


def run(repo, *args):
    return subprocess.run(
        [sys.executable, str(repo / "scripts" / SCRIPT.name), "demo", "--source", str(repo / "src"), *args],
        capture_output=True, text=True,
    )


def edit(path, old, new):
    path.write_text(path.read_text().replace(old, new))


def test_check_reports_nothing_when_upstream_unchanged(repo):
    r = run(repo, "--check")
    assert r.returncode == 0, r.stdout + r.stderr


def test_check_lists_changed_files(repo):
    edit(repo / "src" / "SKILL.md", "line 2\n", "line 2 up\n")
    r = run(repo, "--check")
    assert r.returncode == 1
    assert "SKILL.md" in r.stdout
    assert (repo / "upstream/demo/SKILL.md").read_text() == LINES


def test_untouched_fork_file_takes_upstream(repo):
    edit(repo / "src" / "SKILL.md", "line 2\n", "line 2 up\n")
    assert run(repo).returncode == 0
    assert "line 2 up" in (repo / "skills/demo/SKILL.md").read_text()
    assert (repo / "upstream/demo/SKILL.md").read_text() == (repo / "src/SKILL.md").read_text()


def test_separate_edits_merge(repo):
    edit(repo / "skills/demo/SKILL.md", "line 9\n", "line 9 mine\n")
    edit(repo / "src/SKILL.md", "line 2\n", "line 2 up\n")
    assert run(repo).returncode == 0
    text = (repo / "skills/demo/SKILL.md").read_text()
    assert "line 9 mine" in text and "line 2 up" in text


def test_overlapping_edits_conflict(repo):
    edit(repo / "skills/demo/SKILL.md", "line 5\n", "line 5 mine\n")
    edit(repo / "src/SKILL.md", "line 5\n", "line 5 up\n")
    r = run(repo)
    assert r.returncode == 1
    assert "SKILL.md" in r.stdout
    text = (repo / "skills/demo/SKILL.md").read_text()
    assert "<<<<<<<" in text and "line 5 mine" in text and "line 5 up" in text
    # 기준본은 새 업스트림으로 넘어가 다시 돌려도 같은 병합을 반복하지 않는다
    assert (repo / "upstream/demo/SKILL.md").read_text() == (repo / "src/SKILL.md").read_text()


def test_added_and_deleted_files(repo):
    (repo / "src/new.py").write_text("new\n")
    (repo / "src/gone.py").unlink()
    assert run(repo).returncode == 0
    assert (repo / "skills/demo/new.py").read_text() == "new\n"
    assert not (repo / "skills/demo/gone.py").exists()
    assert not (repo / "upstream/demo/gone.py").exists()


def test_deleted_upstream_file_edited_in_fork_is_kept(repo):
    (repo / "skills/demo/gone.py").write_text("mine\n")
    (repo / "src/gone.py").unlink()
    r = run(repo)
    assert r.returncode == 1
    assert (repo / "skills/demo/gone.py").read_text() == "mine\n"


def test_fork_only_files_are_left_alone(repo):
    (repo / "skills/demo/tests").mkdir()
    (repo / "skills/demo/tests/t.py").write_text("t\n")
    edit(repo / "src/SKILL.md", "line 2\n", "line 2 up\n")
    assert run(repo).returncode == 0
    assert (repo / "skills/demo/tests/t.py").read_text() == "t\n"


def test_pycache_is_ignored(repo):
    (repo / "src/__pycache__").mkdir()
    (repo / "src/__pycache__/x.pyc").write_bytes(b"\0")
    assert run(repo, "--check").returncode == 0


def test_missing_source_exits_2(repo):
    shutil.rmtree(repo / "src")
    assert run(repo, "--check").returncode == 2
