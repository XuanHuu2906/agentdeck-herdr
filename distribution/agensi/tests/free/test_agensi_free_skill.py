"""Comprehensive deterministic QA test suite for AgentDeck Free Agensi skill (F-T01..F-T22)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
FREE_DIR = REPO_ROOT / "distribution" / "agensi" / "free"
SCRIPTS_DIR = FREE_DIR / "scripts"
BUILDER_SCRIPT = REPO_ROOT / "distribution" / "agensi" / "tools" / "build_agensi_package.py"


def _run_script(script_path: Path, payload: Any, *, cwd: Path | None = None, raw_stdin: bytes | None = None) -> tuple[int, dict[str, Any] | None, str, str]:
    stdin_bytes = raw_stdin if raw_stdin is not None else json.dumps(payload).encode("utf-8")
    proc = subprocess.run(
        [sys.executable, str(script_path)],
        input=stdin_bytes,
        capture_output=True,
        cwd=str(cwd) if cwd else None,
        timeout=15,
        check=False,
    )
    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")
    parsed = None
    try:
        parsed = json.loads(stdout)
    except json.JSONDecodeError:
        pass
    return proc.returncode, parsed, stdout, stderr


def _init_temp_git_repo(tmp_dir: Path) -> Path:
    repo = tmp_dir / "sample-repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True)
    (repo / "README.md").write_text("# Sample Repo\n", encoding="utf-8")
    (repo / "pyproject.toml").write_text('[project]\nname = "sample"\ndependencies = ["fastapi", "pytest"]\n', encoding="utf-8")
    (repo / "src").mkdir()
    (repo / "src" / "app.py").write_text("def hello():\n    return 'ok'\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "chore: init"], cwd=repo, check=True, capture_output=True)
    return repo


class TestAgentDeckAgensiFree(unittest.TestCase):
    # F-T01: English/Vietnamese simple explanation -> direct / no worker
    def test_f_t01_bilingual_simple_explanation(self) -> None:
        for req in (
            "Explain how the HTML parser works in this repo",
            "Giải thích giúp tôi cách module router hoạt động",
        ):
            rc, out, _, _ = _run_script(SCRIPTS_DIR / "classify_task.py", {"request": req})
            self.assertEqual(rc, 0)
            assert out is not None
            self.assertEqual(out["complexity"], "simple")
            self.assertEqual(out["recommended_role"], "leader")
            self.assertFalse(out["needs_worker"])
            self.assertFalse(out["requires_confirmation"])

    # F-T02: Implement + test request -> both objectives represented
    def test_f_t02_combined_implement_and_test(self) -> None:
        rc, out, _, _ = _run_script(
            SCRIPTS_DIR / "classify_task.py",
            {"request": "Implement the /api/orders backend endpoint and add unit tests with pytest"},
        )
        self.assertEqual(rc, 0)
        assert out is not None
        self.assertEqual(out["task_type"], "feature_implementation")
        self.assertIn("testing", out["secondary_objectives"])
        self.assertIn("backend-developer", out["recommended_roles"])
        self.assertIn("tester", out["recommended_roles"])
        self.assertTrue(out["needs_worker"])

    # F-T03: Critical auth/payment/migration task -> risk flagged; confirmation gate
    def test_f_t03_critical_risk_confirmation(self) -> None:
        for req in (
            "Implement OAuth login and database migration for payment billing",
            "Cập nhật chức năng đăng nhập và thanh toán",
        ):
            rc, out, _, _ = _run_script(SCRIPTS_DIR / "classify_task.py", {"request": req})
            self.assertEqual(rc, 0)
            assert out is not None
            self.assertEqual(out["complexity"], "critical")
            self.assertTrue(out["requires_confirmation"])
            self.assertTrue(len(out["risk_flags"]) >= 1)
            self.assertEqual(out["suggested_review_level"], "independent_review_required")

    # F-T04: Valid graph and dependencies -> stable ready order
    def test_f_t04_valid_dag_stable_ready_order(self) -> None:
        payload = {
            "profile": "performance",
            "delegation_mode": "auto",
            "host_capabilities": {"native_delegation": "supported", "max_concurrent_workers": 2, "edit_workspace": "supported"},
            "tasks": [
                {"task_id": "t2", "role": "frontend-developer", "dependencies": [], "allowed_scope": ["web/app.tsx"], "status": "pending", "priority": "normal"},
                {"task_id": "t1", "role": "backend-developer", "dependencies": [], "allowed_scope": ["api/orders.py"], "status": "pending", "priority": "high"},
                {"task_id": "t3", "role": "tester", "dependencies": ["t1", "t2"], "allowed_scope": ["tests/test_orders.py"], "status": "pending", "priority": "normal"},
            ],
        }
        rc, out, _, _ = _run_script(SCRIPTS_DIR / "validate_task_graph.py", payload)
        self.assertEqual(rc, 0)
        assert out is not None
        self.assertTrue(out["ok"])
        self.assertEqual(out["ready_tasks"], ["t1", "t2"])
        self.assertEqual([d["task_id"] for d in out["dispatchable_tasks"]], ["t1", "t2"])

    # F-T05: Duplicate / missing dependency / self-cycle / multi-node cycle -> rejected
    def test_f_t05_invalid_graphs_rejected(self) -> None:
        cases = [
            # duplicate
            [{"task_id": "t1", "dependencies": []}, {"task_id": "t1", "dependencies": []}],
            # missing dep
            [{"task_id": "t1", "dependencies": ["missing"]}],
            # self-cycle
            [{"task_id": "t1", "dependencies": ["t1"]}],
            # multi-node cycle
            [
                {"task_id": "a", "dependencies": ["c"]},
                {"task_id": "b", "dependencies": ["a"]},
                {"task_id": "c", "dependencies": ["b"]},
            ],
        ]
        for tasks in cases:
            rc, out, _, _ = _run_script(SCRIPTS_DIR / "validate_task_graph.py", {"tasks": tasks})
            self.assertEqual(rc, 1)
            assert out is not None
            self.assertFalse(out["ok"])
            self.assertTrue(len(out["errors"]) >= 1)

    # F-T06: Dependency incomplete/failed -> downstream task not dispatched
    def test_f_t06_failed_or_incomplete_dep_blocks_downstream(self) -> None:
        payload = {
            "profile": "performance",
            "delegation_mode": "auto",
            "host_capabilities": {"native_delegation": "supported", "max_concurrent_workers": 2, "edit_workspace": "supported"},
            "tasks": [
                {"task_id": "t1", "role": "backend-developer", "dependencies": [], "allowed_scope": ["api/a.py"], "status": "failed"},
                {"task_id": "t2", "role": "tester", "dependencies": ["t1"], "allowed_scope": ["tests/a.py"], "status": "pending"},
            ],
            "proposed_transitions": [{"task_id": "t2", "to_status": "running"}],
        }
        rc, out, _, _ = _run_script(SCRIPTS_DIR / "validate_task_graph.py", payload)
        self.assertEqual(rc, 1)
        assert out is not None
        self.assertNotIn("t2", out["ready_tasks"])
        self.assertEqual(out["blocked_tasks"][0]["task_id"], "t2")

    # F-T07: File vs parent directory overlap -> conflict
    def test_f_t07_parent_directory_overlap(self) -> None:
        payload = {
            "scopes": [
                {"task_id": "t1", "role": "backend-developer", "allowed_scope": ["src/api"]},
                {"task_id": "t2", "role": "backend-developer", "allowed_scope": ["src/api/orders.py"]},
            ]
        }
        rc, out, _, _ = _run_script(SCRIPTS_DIR / "check_file_scope.py", payload)
        self.assertEqual(rc, 1)
        assert out is not None
        self.assertFalse(out["ok"])
        self.assertEqual(len(out["conflicts"]), 1)

    # F-T08: Path traversal, external symlink, absolute path -> rejected
    def test_f_t08_traversal_symlink_absolute_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            repo = td_path / "repo"
            repo.mkdir()
            outside = td_path / "secret.txt"
            outside.write_text("top-secret", encoding="utf-8")
            link = repo / "escape_link"
            link.symlink_to(outside)

            for bad_path in ("../secret.txt", "/etc/passwd", "escape_link", "C:\\Windows\\System32"):
                rc, out, _, _ = _run_script(
                    SCRIPTS_DIR / "check_file_scope.py",
                    {"repo_root": str(repo), "scopes": [{"task_id": "t1", "allowed_scope": [bad_path]}]},
                )
                self.assertEqual(rc, 1, f"Expected rejection for {bad_path!r}")
                assert out is not None
                self.assertFalse(out["ok"])

    # F-T09: Unknown write scope or no native tools -> no unsafe parallel execution
    def test_f_t09_unknown_write_scope_blocks_parallel(self) -> None:
        payload = {
            "profile": "performance",
            "delegation_mode": "auto",
            "host_capabilities": {"native_delegation": "supported", "max_concurrent_workers": 2, "edit_workspace": "supported"},
            "tasks": [
                {"task_id": "t1", "role": "backend-developer", "dependencies": [], "allowed_scope": ["src/a.py"], "status": "ready"},
                {"task_id": "t2", "role": "frontend-developer", "dependencies": [], "allowed_scope": [], "status": "ready"},
            ],
        }
        rc, out, _, _ = _run_script(SCRIPTS_DIR / "validate_task_graph.py", payload)
        self.assertEqual(rc, 0)
        assert out is not None
        self.assertEqual([d["task_id"] for d in out["dispatchable_tasks"]], ["t1"])
        self.assertTrue(any(s["task_id"] == "t2" for s in out["skipped_dispatch"]))

    # F-T10: Profile/user/host cap conflict -> stricter effective cap
    def test_f_t10_stricter_effective_cap(self) -> None:
        payload = {
            "profile": "deep-review",
            "delegation_mode": "auto",
            "host_capabilities": {"native_delegation": "supported", "max_concurrent_workers": 1, "edit_workspace": "supported"},
            "user_policy": {"max_workers": 3, "allow_deep_review_override": True},
            "tasks": [],
        }
        rc, out, _, _ = _run_script(SCRIPTS_DIR / "validate_task_graph.py", payload)
        self.assertEqual(rc, 0)
        assert out is not None
        self.assertEqual(out["budget"]["profile_nominal_cap"], 3)
        self.assertEqual(out["budget"]["effective_worker_cap"], 1)
        self.assertTrue(len(out["policy_conflicts"]) >= 1)

    # F-T11: eco / leader-only -> workers blocked
    def test_f_t11_eco_and_leader_only_block_workers(self) -> None:
        for profile, mode in (("eco", "auto"), ("performance", "leader-only")):
            payload = {
                "profile": profile,
                "delegation_mode": mode,
                "host_capabilities": {"native_delegation": "supported", "max_concurrent_workers": 2, "edit_workspace": "supported"},
                "tasks": [],
            }
            rc, out, _, _ = _run_script(SCRIPTS_DIR / "validate_task_graph.py", payload)
            self.assertEqual(rc, 0)
            assert out is not None
            self.assertEqual(out["budget"]["effective_worker_cap"], 0)
            self.assertFalse(out["budget"]["workers_allowed"])

    # F-T12: review-only and no delegation -> blocked / plan-only, not silent editing
    def test_f_t12_review_only_without_delegation_is_plan_only(self) -> None:
        for mode in ("review-only", "delegate-first"):
            payload = {
                "profile": "balanced",
                "delegation_mode": mode,
                "host_capabilities": {"native_delegation": "unsupported", "edit_workspace": "supported"},
                "tasks": [
                    {"task_id": "t1", "role": "backend-developer", "dependencies": [], "allowed_scope": ["src/a.py"], "status": "ready"}
                ],
            }
            rc, out, _, _ = _run_script(SCRIPTS_DIR / "validate_task_graph.py", payload)
            self.assertEqual(rc, 0)
            assert out is not None
            self.assertEqual(out["budget"]["execution_mode"], "plan-only")
            self.assertTrue(out["budget"]["silent_direct_edit_blocked"])
            self.assertEqual(out["dispatchable_tasks"], [])

    # F-T13: Reviewer attempts edit -> policy violation not marked OK
    def test_f_t13_reviewer_edit_policy_violation(self) -> None:
        rc, out, _, _ = _run_script(
            SCRIPTS_DIR / "check_file_scope.py",
            {
                "role": "code-reviewer",
                "allowed_scope": ["src/app.py"],
                "actual_changed": ["src/app.py"],
            },
        )
        self.assertEqual(rc, 1)
        assert out is not None
        self.assertFalse(out["ok"])
        self.assertFalse(out["change_check"]["scope_ok"])
        self.assertTrue(len(out["change_check"]["policy_violations"]) >= 1)

    # F-T14: Test fails or evidence missing/stale -> no verified completion
    def test_f_t14_test_failed_missing_or_stale(self) -> None:
        base_task = {"task_id": "t1", "role": "backend-developer", "task_type": "feature_implementation", "complexity": "medium"}
        cases = [
            {"status": "failed", "task_id": "t1", "revision": "abc123", "command": "pytest", "output_summary": "1 failed"},
            {"status": "not_run", "task_id": "t1", "revision": "abc123"},
            {"status": "passed", "task_id": "t1", "revision": "oldrev", "command": "pytest", "output_summary": "5 passed"},
            {"status": "passed", "task_id": "t1", "revision": "abc123"},  # missing command/output
        ]
        for test_ev in cases:
            rc, out, _, _ = _run_script(
                SCRIPTS_DIR / "verify_completion.py",
                {
                    "action": "verify_completion",
                    "task": base_task,
                    "current_revision": "abc123",
                    "scope_evidence": {"scope_ok": True},
                    "test_evidence": test_ev,
                    "review_evidence": {"status": "passed", "reviewer_type": "self", "task_id": "t1", "revision": "abc123"},
                },
            )
            self.assertEqual(rc, 1)
            assert out is not None
            self.assertFalse(out["verified_completion"])

    # F-T15: Mandatory review missing/fails -> no verified completion
    def test_f_t15_mandatory_review_missing_or_fails(self) -> None:
        task = {"task_id": "t1", "role": "backend-developer", "task_type": "feature_implementation", "complexity": "critical", "user_confirmed": True}
        for rev_ev in (
            {"status": "unavailable", "reviewer_type": "none", "task_id": "t1", "revision": "abc123"},
            {"status": "passed", "reviewer_type": "self", "task_id": "t1", "revision": "abc123"},
            {"status": "changes_requested", "reviewer_type": "independent", "task_id": "t1", "revision": "abc123"},
        ):
            rc, out, _, _ = _run_script(
                SCRIPTS_DIR / "verify_completion.py",
                {
                    "action": "verify_completion",
                    "task": task,
                    "current_revision": "abc123",
                    "scope_evidence": {"scope_ok": True},
                    "test_evidence": {"status": "passed", "task_id": "t1", "revision": "abc123", "command": "pytest", "output_summary": "ok"},
                    "review_evidence": rev_ev,
                },
            )
            self.assertEqual(rc, 1)
            assert out is not None
            self.assertFalse(out["verified_completion"])

    # F-T16: Retry repeated/exhausted -> rejected or terminal failed state
    def test_f_t16_retry_duplicate_and_exhaustion(self) -> None:
        # Duplicate failed approach rejected
        rc1, out1, _, _ = _run_script(
            SCRIPTS_DIR / "verify_completion.py",
            {
                "action": "evaluate_retry",
                "task": {"task_id": "t1", "retries": 1, "max_retries": 2, "failed_approaches": ["increase timeout to 5s"]},
                "proposed_approach": "  Increase   Timeout to 5s ",
            },
        )
        self.assertEqual(rc1, 1)
        assert out1 is not None
        self.assertEqual(out1["reason_code"], "duplicate_failed_approach")
        self.assertFalse(out1["retry_allowed"])

        # Exhausted retries returns durable terminal failed state
        rc2, out2, _, _ = _run_script(
            SCRIPTS_DIR / "verify_completion.py",
            {
                "action": "evaluate_retry",
                "task": {"task_id": "t1", "retries": 2, "max_retries": 2, "failed_approaches": ["a1", "a2"]},
                "proposed_approach": "a3",
                "failure_reason": "test still failing",
            },
        )
        self.assertEqual(rc2, 1)
        assert out2 is not None
        self.assertTrue(out2["exhausted"])
        self.assertEqual(out2["updated_task"]["status"], "failed")
        self.assertIn("test still failing", out2["updated_task"]["failed_approaches"])

    # F-T17: Existing dirty/staged/untracked repository -> preserved and distinguished
    def test_f_t17_dirty_staged_untracked_distinguished(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_temp_git_repo(Path(td))
            (repo / "staged.txt").write_text("staged\n", encoding="utf-8")
            subprocess.run(["git", "add", "staged.txt"], cwd=repo, check=True, capture_output=True)
            (repo / "src" / "app.py").write_text("def hello():\n    return 'dirty'\n", encoding="utf-8")
            (repo / "untracked.txt").write_text("untracked\n", encoding="utf-8")

            rc, out, _, _ = _run_script(SCRIPTS_DIR / "inspect_project.py", {"repo_root": str(repo), "include_git": True})
            self.assertEqual(rc, 0)
            assert out is not None
            g = out["git"]
            self.assertEqual(g["staged_files"], ["staged.txt"])
            self.assertEqual(g["unstaged_files"], ["src/app.py"])
            self.assertEqual(g["untracked_files"], ["untracked.txt"])

            # Verify check_file_scope preserves pre-existing files and only attributes new worker file
            rc2, out2, _, _ = _run_script(
                SCRIPTS_DIR / "check_file_scope.py",
                {
                    "repo_root": str(repo),
                    "role": "backend-developer",
                    "allowed_scope": ["src/new_feature.py"],
                    "baseline": g,
                    "actual_changed": ["staged.txt", "src/app.py", "untracked.txt", "src/new_feature.py"],
                },
            )
            self.assertEqual(rc2, 0)
            assert out2 is not None
            self.assertEqual(out2["change_check"]["attributed_changes"], ["src/new_feature.py"])
            self.assertEqual(sorted(out2["change_check"]["pre_existing_files"]), ["src/app.py", "staged.txt", "untracked.txt"])
            self.assertEqual(out2["change_check"]["modified_pre_existing_files"], [])

            # Tampering with a pre-existing untracked file MUST be caught via baseline file_hashes
            (repo / "untracked.txt").write_text("tampered by worker\n", encoding="utf-8")
            rc3, out3, _, _ = _run_script(
                SCRIPTS_DIR / "check_file_scope.py",
                {
                    "repo_root": str(repo),
                    "role": "backend-developer",
                    "allowed_scope": ["src/new_feature.py"],
                    "baseline": g,
                    "actual_changed": ["staged.txt", "src/app.py", "untracked.txt", "src/new_feature.py"],
                },
            )
            self.assertEqual(rc3, 1)
            assert out3 is not None
            self.assertIn("untracked.txt", out3["change_check"]["modified_pre_existing_files"])
            self.assertIn("untracked.txt", out3["change_check"]["out_of_scope_files"])

    # F-T18: Session summary stale after revision change -> revalidate/flag stale
    def test_f_t18_session_summary_stale_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = _init_temp_git_repo(Path(td))
            rc1, out1, _, _ = _run_script(SCRIPTS_DIR / "inspect_project.py", {"repo_root": str(repo)})
            self.assertEqual(rc1, 0)
            assert out1 is not None
            old_head = out1["git"]["head"]

            # Make a new commit
            (repo / "README.md").write_text("# Updated\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "docs: update"], cwd=repo, check=True, capture_output=True)

            rc2, out2, _, _ = _run_script(
                SCRIPTS_DIR / "inspect_project.py",
                {
                    "repo_root": str(repo),
                    "session_summary": {"recorded_head": old_head, "recorded_branch": "main", "recorded_dirty_files": []},
                },
            )
            self.assertEqual(rc2, 0)
            assert out2 is not None
            self.assertTrue(out2["session_staleness"]["is_stale"])
            self.assertTrue(any("git_head_changed" in r for r in out2["session_staleness"]["reasons"]))

    # F-T19: Host lacks Python or terminal -> honest plan-only / limited mode
    def test_f_t19_host_lacks_edit_or_terminal_plan_only(self) -> None:
        rc, out, _, _ = _run_script(
            SCRIPTS_DIR / "validate_task_graph.py",
            {
                "profile": "balanced",
                "delegation_mode": "auto",
                "host_capabilities": {"edit_workspace": "unsupported", "terminal": "unsupported", "native_delegation": "unsupported"},
                "tasks": [{"task_id": "t1", "role": "backend-developer", "dependencies": [], "allowed_scope": ["src/a.py"], "status": "ready"}],
            },
        )
        self.assertEqual(rc, 0)
        assert out is not None
        self.assertEqual(out["budget"]["execution_mode"], "plan-only")
        self.assertEqual(out["dispatchable_tasks"], [])

    # F-T20: Malformed or oversized input -> bounded failure with meaningful error
    def test_f_t20_malformed_and_oversized_inputs(self) -> None:
        for script_name in ("classify_task.py", "validate_task_graph.py", "check_file_scope.py", "inspect_project.py", "verify_completion.py"):
            sp = SCRIPTS_DIR / script_name
            rc1, out1, _, _ = _run_script(sp, None, raw_stdin=b"{not valid json")
            self.assertEqual(rc1, 2)
            assert out1 is not None
            self.assertEqual(out1["error_code"], "invalid_json")

            rc2, out2, _, _ = _run_script(sp, None, raw_stdin=b" " * 300000)
            self.assertEqual(rc2, 2)
            assert out2 is not None
            self.assertEqual(out2["error_code"], "input_too_large")

    # F-T21: Script execution as individually delivered temp files (Agensi delivery model)
    def test_f_t21_standalone_temp_file_execution(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            samples = {
                "classify_task.py": {"request": "Explain this function"},
                "validate_task_graph.py": {"tasks": [{"task_id": "t1", "dependencies": [], "allowed_scope": ["a.py"], "status": "ready"}]},
                "check_file_scope.py": {"scopes": [{"task_id": "t1", "allowed_scope": ["src/a.py"]}]},
                "inspect_project.py": {"repo_root": str(td_path), "include_git": False},
                "verify_completion.py": {
                    "action": "verify_completion",
                    "task": {"task_id": "t1", "task_type": "documentation", "complexity": "simple"},
                    "scope_evidence": {"scope_ok": True},
                    "test_evidence": {"status": "not_applicable", "rationale": "docs only"},
                    "review_evidence": {"status": "not_applicable"},
                },
            }
            for script_name, payload in samples.items():
                isolated_dir = td_path / f"iso_{script_name}"
                isolated_dir.mkdir()
                copied = isolated_dir / script_name
                shutil.copy2(SCRIPTS_DIR / script_name, copied)
                rc, out, _, stderr = _run_script(copied, payload, cwd=isolated_dir)
                self.assertEqual(rc, 0, f"{script_name} failed in isolated dir: {stderr}")
                assert out is not None
                self.assertTrue(out.get("ok"))

    # F-T22: ZIP audit (secrets, paths, file types, size, license, SKILL.md at root)
    def test_f_t22_zip_builder_and_audit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_zip = Path(td) / "test-free.zip"
            proc = subprocess.run(
                [sys.executable, str(BUILDER_SCRIPT), "--src", str(FREE_DIR), "--out", str(out_zip)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"Builder failed: {proc.stdout}\n{proc.stderr}")
            data = json.loads(proc.stdout)
            self.assertTrue(data["ok"])
            self.assertTrue(out_zip.is_file())
            with zipfile.ZipFile(out_zip, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("SKILL.md", names)
                self.assertIn("LICENSE", names)
                self.assertIn("NOTICE", names)
                self.assertIn("THIRD_PARTY_NOTICES.md", names)
                self.assertFalse(any(n.startswith("free/") for n in names))


if __name__ == "__main__":
    unittest.main()
