"""Regression tests reproducing Independent Release Audit findings A01–A10."""

from __future__ import annotations

import json
import os
import stat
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
    subprocess.run(["git", "config", "user.name", "Audit Test"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "audit@example.com"], cwd=repo, check=True, capture_output=True)
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "chore: init"], cwd=repo, check=True, capture_output=True)
    return repo


class TestHardeningA01ToA10(unittest.TestCase):
    # A01: Missing scope_evidence, missing test output, missing evidence revision, invalid reviewer_type
    def test_a01_missing_evidence_fields_rejected(self) -> None:
        rc, out, _, _ = _run(
            "verify_completion.py",
            {
                "task": {"task_id": "x", "complexity": "medium"},
                "test_evidence": {"status": "passed", "command": "pytest"},
                "review_evidence": {"status": "passed"},
            },
        )
        self.assertEqual(rc, 1)
        assert out is not None
        self.assertFalse(out["verified_completion"])
        self.assertNotEqual(out["gate_results"].get("scope"), "passed")
        self.assertNotEqual(out["gate_results"].get("tests"), "passed")

        # current_revision present, evidence missing revision -> must fail
        rc2, out2, _, _ = _run(
            "verify_completion.py",
            {
                "task": {"task_id": "x", "complexity": "medium"},
                "current_revision": "abc1234",
                "scope_evidence": {"scope_ok": True},
                "test_evidence": {"status": "passed", "task_id": "x", "command": "pytest", "output_summary": "1 passed"},
                "review_evidence": {"status": "passed", "task_id": "x", "reviewer_type": "self", "findings": []},
            },
        )
        self.assertEqual(rc2, 1)
        assert out2 is not None
        self.assertFalse(out2["verified_completion"])

    # A02: Critical confirmation cannot be disabled; unresolved critical/major review findings block
    def test_a02_critical_confirmation_and_unresolved_findings(self) -> None:
        rc, out, _, _ = _run(
            "verify_completion.py",
            {
                "task": {"task_id": "x", "complexity": "critical", "requires_confirmation": False},
                "current_revision": "rev1",
                "scope_evidence": {"scope_ok": True},
                "test_evidence": {"status": "passed", "task_id": "x", "revision": "rev1", "command": "pytest", "output_summary": "ok"},
                "review_evidence": {
                    "status": "passed",
                    "task_id": "x",
                    "revision": "rev1",
                    "reviewer_type": "independent",
                    "findings": [{"severity": "critical", "issue": "unresolved", "status": "open"}],
                },
            },
        )
        self.assertEqual(rc, 1)
        assert out is not None
        self.assertFalse(out["verified_completion"])
        self.assertEqual(out["gate_results"].get("confirmation"), "failed")
        self.assertEqual(out["gate_results"].get("review"), "failed")

    # A03: Empty allowed_scope cannot authorize writes; read-only role cannot be overridden
    def test_a03_empty_scope_and_readonly_invariant(self) -> None:
        rc1, out1, _, _ = _run(
            "check_file_scope.py",
            {"role": "backend-developer", "allowed_scope": [], "actual_changed": ["notes.txt"]},
        )
        self.assertEqual(rc1, 1)
        assert out1 is not None
        self.assertFalse(out1["change_check"]["scope_ok"])

        rc2, out2, _, _ = _run(
            "check_file_scope.py",
            {"role": "code-reviewer", "read_only": False, "allowed_scope": ["src/a.py"], "actual_changed": ["src/a.py"]},
        )
        self.assertEqual(rc2, 1)
        assert out2 is not None
        self.assertFalse(out2["change_check"]["scope_ok"])
        self.assertTrue(out2["change_check"]["read_only"])

    # A04: Case-sensitive authorization on POSIX + internal symlink alias conflict detection
    def test_a04_case_authorization_and_internal_symlink_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            # Case mismatch on POSIX must NOT be authorized
            rc1, out1, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(repo), "role": "backend-developer", "allowed_scope": ["src/a.py"], "actual_changed": ["src/A.py"]},
            )
            self.assertEqual(rc1, 1)
            assert out1 is not None
            self.assertFalse(out1["change_check"]["scope_ok"])

            # Internal symlink alias -> src must conflict with src/a.py
            (repo / "alias").symlink_to(repo / "src")
            rc2, out2, _, _ = _run(
                "check_file_scope.py",
                {
                    "repo_root": str(repo),
                    "scopes": [
                        {"task_id": "t1", "role": "backend-developer", "allowed_scope": ["src/a.py"]},
                        {"task_id": "t2", "role": "backend-developer", "allowed_scope": ["alias/a.py"]},
                    ],
                },
            )
            self.assertEqual(rc2, 1)
            assert out2 is not None
            self.assertTrue(len(out2["conflicts"]) >= 1 or len(out2["errors"]) >= 1)

    # A05: Baseline dirty deletion/revert, large untracked, unstage, Unicode filename, worker_modified_files bypass
    def test_a05_baseline_integrity_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            # Setup: 1) untracked file to delete, 2) staged file to unstage, 3) large untracked >1MB, 4) Vietnamese filename
            (repo / "keep_me.txt").write_text("user data\n", encoding="utf-8")
            (repo / "staged.txt").write_text("staged\n", encoding="utf-8")
            subprocess.run(["git", "add", "staged.txt"], cwd=repo, check=True, capture_output=True)
            (repo / "big.bin").write_bytes(b"A" * 1048577)
            (repo / "ghi_chú.txt").write_text("xin chào\n", encoding="utf-8")

            rc_b, base_out, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc_b, 0)
            assert base_out is not None
            baseline = base_out["git"]
            # Vietnamese filename must not be C-quoted
            self.assertIn("ghi_chú.txt", baseline["untracked_files"])

            # 1) Delete pre-existing untracked file -> must fail
            (repo / "keep_me.txt").unlink()
            rc_del, out_del, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(repo), "role": "backend-developer", "allowed_scope": ["src/a.py"], "baseline": baseline, "actual_changed": ["staged.txt", "big.bin", "ghi_chú.txt"]},
            )
            self.assertEqual(rc_del, 1)
            assert out_del is not None
            self.assertFalse(out_del["change_check"]["scope_ok"])

            # Restore keep_me.txt; unstage staged.txt -> must fail (status transition)
            (repo / "keep_me.txt").write_text("user data\n", encoding="utf-8")
            subprocess.run(["git", "reset", "HEAD", "--", "staged.txt"], cwd=repo, check=True, capture_output=True)
            rc_unst, out_unst, _, _ = _run(
                "check_file_scope.py",
                {"repo_root": str(repo), "role": "backend-developer", "allowed_scope": ["src/a.py"], "baseline": baseline, "actual_changed": ["keep_me.txt", "staged.txt", "big.bin", "ghi_chú.txt"]},
            )
            self.assertEqual(rc_unst, 1)
            assert out_unst is not None
            self.assertFalse(out_unst["change_check"]["scope_ok"])

            # 5) worker_modified_files cannot drop unexplained actual_changed files
            rc_wm, out_wm, _, _ = _run(
                "check_file_scope.py",
                {
                    "role": "backend-developer",
                    "allowed_scope": ["src/a.py"],
                    "actual_changed": ["src/a.py", "notes.txt"],
                    "worker_modified_files": ["src/a.py"],
                },
            )
            self.assertEqual(rc_wm, 1)
            assert out_wm is not None
            self.assertFalse(out_wm["change_check"]["scope_ok"])

    # A06: Git fsmonitor hook must NOT execute; subdir repo_root must not leak parent repo files
    def test_a06_git_fsmonitor_disabled_and_root_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            repo = _init_repo(td_path)
            marker = td_path / "hook_ran.marker"
            hook = td_path / "benign_hook.sh"
            hook.write_text(f"#!/bin/sh\necho ran > {marker}\n", encoding="utf-8")
            hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
            subprocess.run(["git", "config", "core.fsmonitor", str(hook)], cwd=repo, check=True, capture_output=True)

            rc, out, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc, 0)
            self.assertFalse(marker.exists(), "Git fsmonitor hook MUST NOT execute during read-only inspection")

            # Subdir check: other.txt in parent must NOT be leaked when inspecting sub/
            (repo / "other.txt").write_text("parent\n", encoding="utf-8")
            sub = repo / "sub"
            sub.mkdir()
            (sub / "b.py").write_text("y = 2\n", encoding="utf-8")
            rc2, out2, _, _ = _run("inspect_project.py", {"repo_root": str(sub), "include_git": True})
            self.assertEqual(rc2, 0)
            assert out2 is not None
            git_info = out2["git"]
            all_paths = (git_info.get("staged_files") or []) + (git_info.get("unstaged_files") or []) + (git_info.get("untracked_files") or [])
            self.assertNotIn("other.txt", all_paths)

    # A07: Snapshot invariants (running > cap, reviewing/testing active, unmet dep on running, invalid graph dispatch=[])
    def test_a07_dag_snapshot_invariants_and_invalid_dispatch_empty(self) -> None:
        # 3 running tasks with performance cap 2 -> must fail
        rc1, out1, _, _ = _run(
            "validate_task_graph.py",
            {
                "profile": "performance",
                "delegation_mode": "auto",
                "host_capabilities": {"native_delegation": "supported", "max_concurrent_workers": 2, "edit_workspace": "supported"},
                "tasks": [
                    {"task_id": "t1", "role": "backend-developer", "allowed_scope": ["a.py"], "status": "running"},
                    {"task_id": "t2", "role": "backend-developer", "allowed_scope": ["b.py"], "status": "running"},
                    {"task_id": "t3", "role": "backend-developer", "allowed_scope": ["c.py"], "status": "running"},
                ],
            },
        )
        self.assertEqual(rc1, 1)
        assert out1 is not None
        self.assertFalse(out1["ok"])
        self.assertEqual(out1["dispatchable_tasks"], [])

        # Graph with cycle a<->b and independent task c -> ok=False AND dispatchable_tasks MUST be empty
        rc2, out2, _, _ = _run(
            "validate_task_graph.py",
            {
                "profile": "performance",
                "delegation_mode": "auto",
                "host_capabilities": {"native_delegation": "supported", "max_concurrent_workers": 2, "edit_workspace": "supported"},
                "tasks": [
                    {"task_id": "a", "dependencies": ["b"], "allowed_scope": ["a.py"], "status": "pending"},
                    {"task_id": "b", "dependencies": ["a"], "allowed_scope": ["b.py"], "status": "pending"},
                    {"task_id": "c", "dependencies": [], "allowed_scope": ["c.py"], "status": "ready"},
                ],
            },
        )
        self.assertEqual(rc2, 1)
        assert out2 is not None
        self.assertFalse(out2["ok"])
        self.assertEqual(out2["dispatchable_tasks"], [])

        # Running task with pending dependency -> must fail
        rc3, out3, _, _ = _run(
            "validate_task_graph.py",
            {
                "profile": "balanced",
                "delegation_mode": "auto",
                "host_capabilities": {"native_delegation": "supported", "max_concurrent_workers": 1, "edit_workspace": "supported"},
                "tasks": [
                    {"task_id": "t1", "dependencies": [], "allowed_scope": ["a.py"], "status": "pending"},
                    {"task_id": "t2", "dependencies": ["t1"], "allowed_scope": ["b.py"], "status": "running"},
                ],
            },
        )
        self.assertEqual(rc3, 1)
        assert out3 is not None
        self.assertFalse(out3["ok"])

    # A08: Session staleness detects project_fingerprint mismatch & dirty file content change on same HEAD
    def test_a08_session_staleness_fingerprint_and_content_change(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
            rc1, out1, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc1, 0)
            assert out1 is not None
            head = out1["git"]["head"]
            ws_fp = out1["git"]["workspace_fingerprint"]
            proj_fp = out1["metadata"]["project_fingerprint"]

            # Modify dirty file content while keeping same HEAD, branch, and dirty filename set
            (repo / "src" / "a.py").write_text("x = 999\n", encoding="utf-8")
            rc2, out2, _, _ = _run(
                "inspect_project.py",
                {
                    "repo_root": str(repo),
                    "include_git": True,
                    "session_summary": {
                        "project_fingerprint": proj_fp,
                        "recorded_head": head,
                        "recorded_branch": "main",
                        "recorded_dirty_files": ["src/a.py"],
                        "recorded_workspace_fingerprint": ws_fp,
                    },
                },
            )
            self.assertEqual(rc2, 0)
            assert out2 is not None
            self.assertTrue(out2["session_staleness"]["is_stale"])

    # A09: Sensitive directories (.ssh/config) must never be hashed in baseline
    def test_a09_sensitive_dirs_never_hashed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / ".ssh").mkdir()
            (repo / ".ssh" / "config").write_text("Host example\n", encoding="utf-8")
            rc, out, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc, 0)
            assert out is not None
            self.assertNotIn(".ssh/config", out["git"].get("file_hashes") or {})

    # A10: Invalid types (retries="abc", package.json=[]) must return structured JSON error, never crash
    def test_a10_strict_json_contract_no_tracebacks(self) -> None:
        rc1, out1, _, _ = _run(
            "verify_completion.py",
            {"action": "evaluate_retry", "task": {"task_id": "t1", "retries": "abc"}, "proposed_approach": "try x"},
        )
        self.assertNotEqual(rc1, 0)
        self.assertIsNotNone(out1)
        assert out1 is not None
        self.assertFalse(out1["ok"])

        with tempfile.TemporaryDirectory() as td:
            repo = _init_repo(Path(td))
            (repo / "package.json").write_text("[]\n", encoding="utf-8")
            rc2, out2, _, _ = _run("inspect_project.py", {"repo_root": str(repo), "include_git": False})
            self.assertEqual(rc2, 0)
            self.assertIsNotNone(out2)
            assert out2 is not None
            self.assertTrue(out2["ok"])


if __name__ == "__main__":
    unittest.main()
