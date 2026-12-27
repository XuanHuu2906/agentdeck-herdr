"""Clean-environment unit tests for AgentDeck orchestrator core."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
ORCH_ROOT = REPO_ROOT / "orchestrator"
if str(ORCH_ROOT) not in sys.path:
    sys.path.insert(0, str(ORCH_ROOT))

from orch_lib import discovery, git_mgr, memory, roles, storage, tasks


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)


class TestAgentDeckCoreUnit(unittest.TestCase):
    def test_discovery_metadata_and_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "atlas-api"
            (root / "backend").mkdir(parents=True)
            (root / "frontend").mkdir(parents=True)
            (root / "backend" / "pom.xml").write_text("<project><artifactId>spring-boot-starter-web</artifactId><dependency>postgresql</dependency></project>")
            (root / "frontend" / "package.json").write_text(json.dumps({
                "dependencies": {"react": "^19.0.0", "vite": "^6.0.0"},
                "devDependencies": {"typescript": "^5.0.0"},
                "scripts": {"test": "vitest"},
            }))
            (root / ".env").write_text("API_KEY=" + "sk-" + "synthetic" + "0" * 18)

            d1 = discovery.discover_project(root)
            self.assertFalse(d1["cache_hit"])
            self.assertIn("Spring Boot", d1["frameworks"])
            self.assertIn("React", d1["frameworks"])
            self.assertNotIn(".env", d1["fingerprint"])
            d2 = discovery.discover_project(root, cached=d1)
            self.assertTrue(d2["cache_hit"])

    def test_memory_save_restore_corrupt_and_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            pa, pb = troot / "atlas-api", troot / "nova-dashboard"
            pa.mkdir(); pb.mkdir()
            mroot = troot / "mem"
            with mock.patch.object(memory, "PROJECTS_MEM_ROOT", mroot):
                memory.ensure_project_memory("atlas-api", pa, run_discovery=True)
                memory.ensure_project_memory("nova-dashboard", pb, run_discovery=True)
                memory.memory_update(
                    "atlas-api", pa,
                    last_session="Built endpoint; API_KEY=" + "sk-" + "test" + "0" * 24,
                    decision="Use PostgreSQL",
                )
                sa = memory.memory_show("atlas-api", pa)
                sb = memory.memory_show("nova-dashboard", pb)
                self.assertIn("[REDACTED_SECRET]", sa["last_session"])
                self.assertNotIn("Use PostgreSQL", sb["decisions"])

                pid = memory.stable_project_id(pa)
                (mroot / pid / "memory-index.json").write_text("{corrupt")
                st = memory.memory_status("atlas-api", pa)
                self.assertTrue(st["recovered_corrupt"])

    def test_roles_8_and_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rfile = Path(tmp) / "roles.json"
            with mock.patch.object(roles, "REGISTRY_FILE", rfile):
                all_r = roles.list_roles()
                self.assertEqual(len(all_r), 8)
                ok, errs = roles.validate_registry()
                self.assertTrue(ok, errs)
                self.assertTrue(roles.inspect_role("code-reviewer")["read_only"])
                roles.set_role_provider("frontend-developer", "codex", project="atlas-api")
                self.assertEqual(roles.inspect_role("frontend-developer", project="atlas-api")["preferred_provider"], "codex")
                with self.assertRaises(ValueError):
                    roles.set_role_provider("backend-developer", "claude")

    def test_task_graph_cycle_overlap_retry_dod(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tfile = Path(tmp) / "tasks.json"
            rfile = Path(tmp) / "roles.json"
            with mock.patch.object(tasks, "TASKS_FILE", tfile), mock.patch.object(roles, "REGISTRY_FILE", rfile):
                t1 = tasks.create_task(project_id="atlas-api", title="API", description="Build API", task_id="t1", allowed_scope=["src/api.py"])
                t2 = tasks.create_task(project_id="atlas-api", title="UI", description="Build UI", task_id="t2", dependencies=["t1"], allowed_scope=["src/ui.ts"])
                self.assertEqual(t1["status"], "ready")
                self.assertEqual(t2["status"], "pending")
                tasks.update_task("t1", status="running")
                with self.assertRaises(ValueError):
                    tasks.create_task(project_id="atlas-api", title="Overlap", description="Overlap", task_id="t3", allowed_scope=["src/api.py"])
                with self.assertRaises(ValueError):
                    tasks.update_task("t1", status="completed")
                tasks.update_task("t1", record_retry_reason="try-1")
                tasks.update_task("t1", record_retry_reason="try-2")
                with self.assertRaises(ValueError):
                    tasks.update_task("t1", record_retry_reason="try-3")
                tasks.update_task("t1", status="completed", test_status="passed", result_summary="Passed")
                self.assertEqual([t for t in tasks.list_tasks(project_id="atlas-api") if t["task_id"] == "t2"][0]["status"], "ready")
                self.assertTrue(tasks._has_cycle({"a": {"dependencies": ["b"]}, "b": {"dependencies": ["a"]}}, "a", ["b"]))

    def test_safe_public_git_defaults_and_opt_in_commit(self) -> None:
        self.assertFalse(git_mgr.DEFAULT_GIT_POLICY["auto_commit"])
        self.assertFalse(git_mgr.DEFAULT_GIT_POLICY["auto_push"])
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "sample-api"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.name", "Example User")
            _git(repo, "config", "user.email", "example@localhost")
            (repo / "app.py").write_text("x = 1\n")
            (repo / "staged.py").write_text("s = 1\n")
            _git(repo, "add", "app.py", "staged.py")
            _git(repo, "commit", "-m", "chore: init")

            # Default policy blocks commit
            (repo / "app.py").write_text("x = 2\n")
            blocked = git_mgr.safe_auto_commit(repo, message="feat(app): update x", files=["app.py"], test_status="passed")
            self.assertFalse(blocked["ok"])
            self.assertEqual(blocked["error_code"], "auto_commit_disabled")

            # Opt-in commits ONLY app.py and preserves staged.py
            (repo / "staged.py").write_text("s = 2\n")
            _git(repo, "add", "staged.py")
            base = git_mgr.capture_git_baseline(repo)
            (repo / "new.py").write_text("n = 1\n")
            ok = git_mgr.safe_auto_commit(
                repo, message="feat(app): add new helper", files=["new.py"],
                baseline=base, test_status="passed", policy={"auto_commit": True},
            )
            self.assertTrue(ok["ok"], ok)
            self.assertFalse(ok["pushed"])
            self.assertEqual(_git(repo, "diff", "--cached", "--name-only").stdout.splitlines(), ["staged.py"])

    def test_path_traversal_and_symlink_safety(self) -> None:
        with self.assertRaises(ValueError):
            storage.validate_safe_path("/tmp/bad\x00path", must_exist=False)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "demo"
            root.mkdir()
            outside = Path(tmp) / "outside.txt"
            outside.write_text("x")
            link = root / "escape"
            link.symlink_to(outside)
            with self.assertRaises(ValueError):
                storage.validate_safe_path(str(link), allow_symlinks_outside=root)


if __name__ == "__main__":
    unittest.main()
