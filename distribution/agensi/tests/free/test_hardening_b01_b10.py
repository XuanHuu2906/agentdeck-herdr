"""Regression tests reproducing Independent Re-audit v0.1.1 findings B01–B10."""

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
    subprocess.run(["git", "config", "user.name", "Reaudit Test"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "reaudit@example.com"], cwd=repo, check=True, capture_output=True)
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "notes.txt").write_text("initial\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "chore: init"], cwd=repo, check=True, capture_output=True)
    return repo


def _positive_completion_payload() -> dict[str, Any]:
    return {
        "task": {"task_id": "x", "complexity": "medium"},
        "current_revision": "rev1",
        "workspace_fingerprint": "fp1",
        "scope_evidence": {"scope_ok": True, "task_id": "x", "revision": "rev1", "workspace_fingerprint": "fp1"},
        "test_evidence": {
            "status": "passed", "command": "pytest", "output_summary": "7 passed",
            "exit_code": 0, "task_id": "x", "revision": "rev1", "workspace_fingerprint": "fp1",
        },
        "review_evidence": {
            "status": "passed", "reviewer_type": "independent", "findings": [],
            "task_id": "x", "revision": "rev1", "workspace_fingerprint": "fp1",
        },
    }


class TestHardeningB01ToB10(unittest.TestCase):
    # B01: Scope binding + mandatory verification context for code tasks
    def test_b01_scope_binding_and_required_context(self) -> None:
        # Positive control must pass
        rc_ok, out_ok, _, _ = _run("verify_completion.py", _positive_completion_payload())
        self.assertEqual(rc_ok, 0)
        assert out_ok is not None
        self.assertTrue(out_ok["verified_completion"])

        # Negative mutations on scope_evidence binding
        for field, bad_val in (("task_id", "other"), ("revision", "old"), ("workspace_fingerprint", "old")):
            p = _positive_completion_payload()
            p["scope_evidence"][field] = bad_val
            rc, out, _, _ = _run("verify_completion.py", p)
            self.assertEqual(rc, 1, f"Expected failure when scope_evidence.{field}={bad_val!r}")
            assert out is not None
            self.assertFalse(out["verified_completion"])

        # Omitting current_revision & workspace_fingerprint entirely on code task must fail
        p_no_ctx = _positive_completion_payload()
        del p_no_ctx["current_revision"]
        del p_no_ctx["workspace_fingerprint"]
        for k in ("scope_evidence", "test_evidence", "review_evidence"):
            p_no_ctx[k].pop("revision", None)
            p_no_ctx[k].pop("workspace_fingerprint", None)
        rc_nc, out_nc, _, _ = _run("verify_completion.py", p_no_ctx)
        self.assertEqual(rc_nc, 1)
        assert out_nc is not None
        self.assertFalse(out_nc["verified_completion"])

    # B02: Test PASS requires strict integer exit_code == 0
    def test_b02_test_exit_code_strict_zero(self) -> None:
        for bad_exit in (None, True, False, "0", 1):
            p = _positive_completion_payload()
            if bad_exit is None:
                del p["test_evidence"]["exit_code"]
            else:
                p["test_evidence"]["exit_code"] = bad_exit
            rc, out, _, _ = _run("verify_completion.py", p)
            self.assertEqual(rc, 1, f"Expected failure for exit_code={bad_exit!r}")
            assert out is not None
            self.assertFalse(out["verified_completion"])

    # B03: Same-status MM staged content change detected via index OID
    def test_b03_staged_index_content_mutation_same_status(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "notes.txt").write_text("staged A\n", encoding="utf-8")
            subprocess.run(["git", "add", "notes.txt"], cwd=repo, check=True, capture_output=True)
            (repo / "notes.txt").write_text("worktree constant\n", encoding="utf-8")

            rc1, base_out, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc1, 0)
            assert base_out is not None
            baseline = base_out["git"]

            # Positive control: unchanged MM passes
            rc_pos, out_pos, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(repo), "role": "backend-developer", "allowed_scope": ["src/a.py"], "baseline": baseline, "actual_changed": ["notes.txt"]},
            )
            self.assertEqual(rc_pos, 0)
            assert out_pos is not None
            self.assertTrue(out_pos["change_check"]["scope_ok"])

            # Mutate staged index to "staged B", then restore identical worktree bytes
            (repo / "notes.txt").write_text("staged B\n", encoding="utf-8")
            subprocess.run(["git", "add", "notes.txt"], cwd=repo, check=True, capture_output=True)
            (repo / "notes.txt").write_text("worktree constant\n", encoding="utf-8")

            rc2, after_out, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc2, 0)
            assert after_out is not None
            self.assertNotEqual(baseline["workspace_fingerprint"], after_out["git"]["workspace_fingerprint"])

            rc_neg, out_neg, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(repo), "role": "backend-developer", "allowed_scope": ["src/a.py"], "baseline": baseline, "actual_changed": ["notes.txt"]},
            )
            self.assertEqual(rc_neg, 1)
            assert out_neg is not None
            self.assertFalse(out_neg["change_check"]["scope_ok"])

    # B04: Truncated baseline (>500 entries) fails closed in scope check and session staleness
    def test_b04_truncated_baseline_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            for i in range(501):
                (repo / f"{i:04d}.txt").write_text("v1\n", encoding="utf-8")

            rc1, base_out, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc1, 0)
            assert base_out is not None
            baseline = base_out["git"]
            self.assertTrue(baseline["truncated_entries"])
            self.assertFalse(baseline["baseline_complete"])

            all_501 = [f"{i:04d}.txt" for i in range(501)]
            rc_sc, out_sc, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(repo), "role": "backend-developer", "allowed_scope": ["0500.txt"], "baseline": baseline, "actual_changed": all_501},
            )
            self.assertEqual(rc_sc, 1)
            assert out_sc is not None
            self.assertFalse(out_sc["change_check"]["scope_ok"])

            # Session staleness must flag incomplete baseline coverage as stale/untrusted
            rc_st, out_st, _, _ = _run(
                "inspect_project.py",
                {
                    "repo_root": str(repo),
                    "include_git": True,
                    "session_summary": {
                        "project_fingerprint": base_out["metadata"]["project_fingerprint"],
                        "recorded_head": baseline["head"],
                        "recorded_branch": baseline["branch"],
                        "recorded_workspace_fingerprint": baseline["workspace_fingerprint"],
                    },
                },
            )
            self.assertEqual(rc_st, 0)
            assert out_st is not None
            self.assertTrue(out_st["session_staleness"]["is_stale"])

    # B05: Out-of-scope lexical symlink pointing to in-scope target must NOT be authorized
    def test_b05_out_of_scope_symlink_to_in_scope_target_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "link").symlink_to(repo / "src" / "a.py")
            rc, out, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(repo), "role": "backend-developer", "allowed_scope": ["src/a.py"], "actual_changed": ["link", "src/a.py"]},
            )
            self.assertEqual(rc, 1)
            assert out is not None
            self.assertFalse(out["change_check"]["scope_ok"])
            self.assertIn("link", out["change_check"]["out_of_scope_files"])

    # B06: Incomplete actual_changed in live Git repo must be reconciled and rejected
    def test_b06_incomplete_actual_changed_detected_against_live_git(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "notes.txt").write_text("dirty user\n", encoding="utf-8")
            rc_b, base_out, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc_b, 0)
            assert base_out is not None
            baseline = base_out["git"]

            # Modify allowed src/a.py AND create out-of-scope outside.txt, but omit outside.txt from actual_changed
            (repo / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
            (repo / "outside.txt").write_text("sneaky\n", encoding="utf-8")
            rc, out, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(repo), "role": "backend-developer", "allowed_scope": ["src/a.py"], "baseline": baseline, "actual_changed": ["notes.txt", "src/a.py"]},
            )
            self.assertEqual(rc, 1)
            assert out is not None
            self.assertFalse(out["change_check"]["scope_ok"])
            self.assertIn("outside.txt", out["change_check"]["out_of_scope_files"])

    # B07: Benign-named symlink pointing to sensitive target (.ssh/config) must NOT hash target content
    def test_b07_benign_symlink_to_sensitive_target_excluded(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / ".ssh").mkdir()
            (repo / ".ssh" / "config").write_text("Host dummy\n", encoding="utf-8")
            (repo / "normal-name").symlink_to(repo / ".ssh" / "config")

            rc, out, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc, 0)
            assert out is not None
            entries = out["git"]["entries"]
            self.assertEqual(entries["normal-name"]["coverage"], "excluded_sensitive")
            self.assertNotIn("normal-name", out["git"]["file_hashes"])

    # B08: Projected transition batch exceeding cap rejected; empty write scope not dispatched
    def test_b08_projected_transitions_and_empty_write_scope(self) -> None:
        # 1) balanced cap=1, two ready tasks transitioned to running simultaneously -> rejected
        rc1, out1, _, _ = _run(
            "validate_task_graph.py",
            {
                "profile": "balanced",
                "delegation_mode": "auto",
                "host_capabilities": {"native_delegation": "supported", "max_concurrent_workers": 2, "edit_workspace": "supported"},
                "tasks": [
                    {"task_id": "t1", "role": "backend-developer", "allowed_scope": ["a.py"], "status": "ready"},
                    {"task_id": "t2", "role": "backend-developer", "allowed_scope": ["b.py"], "status": "ready"},
                ],
                "proposed_transitions": [
                    {"task_id": "t1", "to_status": "running"},
                    {"task_id": "t2", "to_status": "running"},
                ],
            },
        )
        self.assertEqual(rc1, 1)
        assert out1 is not None
        self.assertFalse(out1["ok"])
        self.assertEqual(out1["dispatchable_tasks"], [])

        # 2) Single ready writable task with empty allowed_scope must NOT be dispatched
        rc2, out2, _, _ = _run(
            "validate_task_graph.py",
            {
                "profile": "performance",
                "delegation_mode": "auto",
                "host_capabilities": {"native_delegation": "supported", "max_concurrent_workers": 2, "edit_workspace": "supported"},
                "tasks": [{"task_id": "t1", "role": "backend-developer", "allowed_scope": [], "status": "ready"}],
            },
        )
        self.assertEqual(rc2, 0)
        assert out2 is not None
        self.assertEqual(out2["dispatchable_tasks"], [])

    # B09: Approved subdirectory repo_root aligned between inspect_project and check_file_scope
    def test_b09_approved_subdir_baseline_alignment(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            sub = repo / "src"
            (sub / "a.py").write_text("x = 2\n", encoding="utf-8")
            (repo / "notes.txt").write_text("parent dirty\n", encoding="utf-8")

            rc1, base_out, _, _ = _run("inspect_project.py", {"repo_root": str(sub), "include_git": True})
            self.assertEqual(rc1, 0)
            assert base_out is not None
            baseline = base_out["git"]
            self.assertIn("a.py", baseline["entries"])
            self.assertNotIn("notes.txt", baseline["entries"])

            # Unchanged dirty a.py inside approved sub/ must PASS scope check
            rc2, out2, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(sub), "role": "backend-developer", "allowed_scope": ["b.py"], "baseline": baseline, "actual_changed": ["a.py"]},
            )
            self.assertEqual(rc2, 0, f"Unexpected subdir failure: {out2}")
            assert out2 is not None
            self.assertTrue(out2["change_check"]["scope_ok"])

    # B10: Malformed review_evidence.scope_violations (string instead of list) fails closed
    def test_b10_malformed_review_scope_violations_and_session_dirty(self) -> None:
        p = _positive_completion_payload()
        p["review_evidence"]["scope_violations"] = "out-of-scope"
        rc, out, _, _ = _run("verify_completion.py", p)
        self.assertEqual(rc, 1)
        assert out is not None
        self.assertFalse(out["verified_completion"])

        # Malformed session_summary.recorded_dirty_files (non-list) returns structured error, no crash
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            rc2, out2, _, _ = _run(
                "inspect_project.py",
                {"repo_root": str(repo), "include_git": True, "session_summary": {"recorded_dirty_files": "not-a-list"}},
            )
            self.assertNotEqual(rc2, 0)
            self.assertIsNotNone(out2)
            assert out2 is not None
            self.assertFalse(out2["ok"])


if __name__ == "__main__":
    unittest.main()
