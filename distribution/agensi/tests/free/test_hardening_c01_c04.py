"""Regression tests reproducing Final Re-audit v0.1.2 findings C01–C04."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DIR = REPO_ROOT / "distribution" / "agensi" / "free" / "scripts"


def _run(script: str, payload: Any) -> tuple[int, dict[str, Any] | None, str, str]:
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script)],
        input=json.dumps(payload).encode("utf-8"),
        capture_output=True,
        timeout=15,
        check=False,
    )
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(out)
    except json.JSONDecodeError:
        parsed = None
    return proc.returncode, parsed, out, err


def _init_repo(base: Path, name: str = "repo") -> Path:
    repo = base / name
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "C-Audit Test"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "caudit@example.com"], cwd=repo, check=True, capture_output=True)
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "notes.txt").write_text("root note\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "chore: init"], cwd=repo, check=True, capture_output=True)
    return repo


class TestHardeningC01ToC04(unittest.TestCase):
    # C01: Subdirectory MM file must capture index_id and detect staged-only mutation
    def test_c01_subdir_mm_index_identity_and_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            sub = repo / "src"
            (sub / "a.py").write_text("staged A\n", encoding="utf-8")
            subprocess.run(["git", "add", "src/a.py"], cwd=repo, check=True, capture_output=True)
            (sub / "a.py").write_text("worktree W\n", encoding="utf-8")

            rc1, base_out, _, _ = _run("inspect_project.py", {"repo_root": str(sub), "include_git": True})
            self.assertEqual(rc1, 0)
            assert base_out is not None
            baseline = base_out["git"]
            self.assertIsNotNone(baseline["entries"]["a.py"]["index_id"])

            # Positive control: unchanged MM in subdir passes
            rc_pos, out_pos, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(sub), "role": "backend-developer", "allowed_scope": ["b.py"], "baseline": baseline, "actual_changed": ["a.py"]},
            )
            self.assertEqual(rc_pos, 0)
            assert out_pos is not None
            self.assertTrue(out_pos["change_check"]["scope_ok"])

            # Mutate staged index to B while restoring identical worktree W
            (sub / "a.py").write_text("staged B\n", encoding="utf-8")
            subprocess.run(["git", "add", "src/a.py"], cwd=repo, check=True, capture_output=True)
            (sub / "a.py").write_text("worktree W\n", encoding="utf-8")

            rc2, after_out, _, _ = _run("inspect_project.py", {"repo_root": str(sub), "include_git": True})
            self.assertEqual(rc2, 0)
            assert after_out is not None
            self.assertNotEqual(baseline["workspace_fingerprint"], after_out["git"]["workspace_fingerprint"])

            rc_neg, out_neg, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(sub), "role": "backend-developer", "allowed_scope": ["b.py"], "baseline": baseline, "actual_changed": ["a.py"]},
            )
            self.assertEqual(rc_neg, 1)
            assert out_neg is not None
            self.assertFalse(out_neg["change_check"]["scope_ok"])

    # C02: Staged rename outside->inside and inside->outside must catch source/dest paths
    def test_c02_staged_rename_source_and_destination_checked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            rc_b, base_out, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc_b, 0)
            assert base_out is not None
            baseline = base_out["git"]

            # 1) Outside-to-inside move: git mv notes.txt src/notes.txt with allowed_scope=["src"] -> FAIL
            subprocess.run(["git", "mv", "notes.txt", "src/notes.txt"], cwd=repo, check=True, capture_output=True)
            rc_after, after_out, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc_after, 0)
            assert after_out is not None
            self.assertIn("notes.txt", after_out["git"]["entries"])
            self.assertIn("src/notes.txt", after_out["git"]["entries"])

            rc_sc, out_sc, _, _ = _run(
                "check_file_scope.py",
                {
                    "repo_root": str(repo),
                    "role": "backend-developer",
                    "allowed_scope": ["src"],
                    "baseline": baseline,
                    "actual_changed": list(after_out["git"]["entries"].keys()),
                },
            )
            self.assertEqual(rc_sc, 1)
            assert out_sc is not None
            self.assertFalse(out_sc["change_check"]["scope_ok"])
            self.assertIn("notes.txt", out_sc["change_check"]["out_of_scope_files"])

            # 2) Positive control: in-scope move (git mv src/a.py src/b.py) with clean baseline and allowed_scope=["src"] -> PASS
            subprocess.run(["git", "mv", "src/notes.txt", "notes.txt"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "mv", "src/a.py", "src/b.py"], cwd=repo, check=True, capture_output=True)
            rc_ok_i, ok_i, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc_ok_i, 0)
            assert ok_i is not None
            rc_ok, out_ok, _, _ = _run(
                "check_file_scope.py",
                {
                    "repo_root": str(repo),
                    "role": "backend-developer",
                    "allowed_scope": ["src"],
                    "baseline": baseline,
                    "actual_changed": list(ok_i["git"]["entries"].keys()),
                },
            )
            self.assertEqual(rc_ok, 0)
            assert out_ok is not None
            self.assertTrue(out_ok["change_check"]["scope_ok"])

    # C03: Git-backed baseline verification without repo_root must fail closed
    def test_c03_git_baseline_requires_live_repo_root(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "dirty.txt").write_text("user\n", encoding="utf-8")
            rc_b, base_out, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc_b, 0)
            assert base_out is not None
            baseline = base_out["git"]

            # Omit repo_root -> must FAIL
            rc_no_root, out_no_root, _, _ = _run(
                "check_file_scope.py",
                {"role": "backend-developer", "allowed_scope": ["src/a.py"], "baseline": baseline, "actual_changed": ["dirty.txt"]},
            )
            self.assertEqual(rc_no_root, 1)
            assert out_no_root is not None
            self.assertFalse(out_no_root["change_check"]["scope_ok"])

            # Positive control: with valid repo_root -> PASS
            rc_ok, out_ok, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(repo), "role": "backend-developer", "allowed_scope": ["src/a.py"], "baseline": baseline, "actual_changed": ["dirty.txt"]},
            )
            self.assertEqual(rc_ok, 0)
            assert out_ok is not None
            self.assertTrue(out_ok["change_check"]["scope_ok"])

    # C04: Empty write scope must NOT dispatch in sequential mode either; scoped/read-only still work
    def test_c04_sequential_mode_blocks_empty_write_scope(self) -> None:
        base_caps = {"native_delegation": "unsupported", "edit_workspace": "supported", "terminal": "supported"}
        # Empty write scope -> NOT dispatched
        rc1, out1, _, _ = _run(
            "validate_task_graph.py",
            {
                "profile": "balanced",
                "delegation_mode": "auto",
                "host_capabilities": base_caps,
                "tasks": [{"task_id": "a", "role": "backend-developer", "allowed_scope": [], "status": "ready"}],
            },
        )
        self.assertEqual(rc1, 0)
        assert out1 is not None
        self.assertEqual(out1["budget"]["execution_mode"], "sequential")
        self.assertEqual(out1["dispatchable_tasks"], [])

        # Positive control: scoped sequential task or read-only task CAN dispatch
        rc2, out2, _, _ = _run(
            "validate_task_graph.py",
            {
                "profile": "balanced",
                "delegation_mode": "auto",
                "host_capabilities": base_caps,
                "tasks": [
                    {"task_id": "a", "role": "backend-developer", "allowed_scope": ["src/a.py"], "status": "ready"},
                    {"task_id": "b", "role": "backend-developer", "allowed_scope": ["src/b.py"], "status": "ready"},
                ],
            },
        )
        self.assertEqual(rc2, 0)
        assert out2 is not None
        self.assertEqual([d["task_id"] for d in out2["dispatchable_tasks"]], ["a"])

        rc3, out3, _, _ = _run(
            "validate_task_graph.py",
            {
                "profile": "balanced",
                "delegation_mode": "auto",
                "host_capabilities": base_caps,
                "tasks": [{"task_id": "r1", "role": "code-reviewer", "allowed_scope": [], "status": "ready"}],
            },
        )
        self.assertEqual(rc3, 0)
        assert out3 is not None
        self.assertEqual([d["task_id"] for d in out3["dispatchable_tasks"]], ["r1"])


if __name__ == "__main__":
    unittest.main()
