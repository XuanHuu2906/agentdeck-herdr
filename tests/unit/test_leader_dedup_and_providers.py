"""Pre-publication tests for Start Leader deduplication (6 cases) and Provider Independence (6 cases)."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
ORCH_ROOT = REPO_ROOT / "orchestrator"
if str(ORCH_ROOT) not in sys.path:
    sys.path.insert(0, str(ORCH_ROOT))

from orch_lib import roles


def _load_orch():
    script = ORCH_ROOT / "launchers" / "agentdeck-orch"
    loader = importlib.machinery.SourceFileLoader("agentdeck_orch_mod", str(script))
    spec = importlib.util.spec_from_loader("agentdeck_orch_mod", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class TestStartLeaderSixCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.orch = _load_orch()

    def test_all_six_leader_deduplication_scenarios(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "atlas-api"
            wt2 = Path(tmp) / "atlas-api-wt2"
            proj.mkdir(); wt2.mkdir()

            # Case 1 & 2: Space exists + plain bash terminal open in same CWD -> NOT a Leader
            plain_term = {
                "address": "t10", "state": "live", "parent": None, "status": None, "reported": True,
                "cwd": str(proj), "foreground": {"name": "bash", "cwd": str(proj)}, "labels": {},
            }
            self.assertFalse(self.orch._is_valid_leader_for_project(plain_term, "atlas-api", proj))

            # Case 3: Active Worker in project -> NOT a Leader
            worker = {
                "address": "t11", "state": "live", "parent": "t99", "status": {"state": "working"}, "reported": True,
                "cwd": str(proj), "foreground": {"name": "codex", "cwd": str(proj)},
                "labels": {"herdr.orch.managed": "1", "herdr.orch.role": "backend-developer", "herdr.orch.project": "atlas-api"},
            }
            self.assertFalse(self.orch._is_valid_leader_for_project(worker, "atlas-api", proj))

            # Case 4: Leader exists in another Space -> VALID Leader, must reuse & focus
            leader_other_space = {
                "address": "t12", "state": "live", "parent": None, "status": {"state": "idle"}, "reported": True,
                "cwd": str(proj), "foreground": {"name": "agy", "cwd": str(proj)},
                "labels": {
                    "herdr.orch.managed": "1", "herdr.orch.role": "leader",
                    "herdr.orch.project": "atlas-api", "herdr.orch.worktree": str(proj),
                    "herdr.space": "sp-other",
                },
            }
            self.assertTrue(self.orch._is_valid_leader_for_project(leader_other_space, "atlas-api", proj))

            # Case 5: Dead/finished Leader record -> NOT reused
            dead_leader = {
                **leader_other_space,
                "address": "t13", "state": "finished",
            }
            self.assertFalse(self.orch._is_valid_leader_for_project(dead_leader, "atlas-api", proj))

            # Case 6: Two different worktrees of same repository -> independent Leaders
            wt2_leader = {
                **leader_other_space,
                "address": "t14", "cwd": str(wt2),
                "foreground": {"name": "agy", "cwd": str(wt2)},
                "labels": {
                    "herdr.orch.managed": "1", "herdr.orch.role": "leader",
                    "herdr.orch.project": "atlas-api", "herdr.orch.worktree": str(wt2),
                },
            }
            self.assertFalse(self.orch._is_valid_leader_for_project(wt2_leader, "atlas-api", proj))
            self.assertTrue(self.orch._is_valid_leader_for_project(wt2_leader, "atlas-api", wt2))

            # Verify cmd_leader_start reuses existing Space when no valid Leader exists, and focuses when valid Leader exists
            calls: list[list[str]] = []

            def fake_run(args, timeout_s=15.0):
                calls.append(args)
                m = mock.MagicMock(returncode=0, stderr="")
                if args[:2] == ["herdr-app", "ls"]:
                    m.stdout = json.dumps({"spaces": [{"id": "sp-existing", "name": "other-space", "folder": str(proj)}]})
                elif args[:3] == ["herdr-app", "do", "tab.new"]:
                    m.stdout = json.dumps({"space": "sp-existing", "tab": "tb-2", "terminal": "t20"})
                else:
                    m.stdout = json.dumps({"ok": True})
                return m

            fake_cfg = {"limits": {"max_active_agents": 4, "max_active_projects": 2, "max_workers_per_project": 1}, "memory_guard": {"min_available_ram_mb": 256, "max_swap_used_percent": 99, "max_psi_some_avg10": 99}}
            fake_projs = {"projects": {"atlas-api": {"name": "atlas-api", "path": str(proj), "space_name": "atlas-api"}}}
            fake_profs = {"default": "balanced", "profiles": {"balanced": {"max_workers_per_project": 1, "allow_worker_spawn": True}}}

            def fake_load(path, default):
                if path == self.orch.CONFIG_FILE: return fake_cfg
                if path == self.orch.PROJECTS_FILE: return fake_projs
                if path == self.orch.PROFILES_FILE: return fake_profs
                return dict(default)

            ns = mock.MagicMock(project="atlas-api", focus=False, no_focus=False)

            # With only plain_term + worker + dead_leader + wt2_leader -> must create new Leader in sp-existing
            with mock.patch.object(self.orch, "_load_json", side_effect=fake_load), \
                 mock.patch.object(self.orch, "_hc_live_terminals", return_value=[plain_term, worker, dead_leader, wt2_leader]), \
                 mock.patch.object(self.orch, "_run_cmd", side_effect=fake_run), \
                 mock.patch.object(self.orch, "_log_event"):
                self.assertEqual(self.orch.cmd_leader_start(ns), 0)
            self.assertTrue(any(c[:3] == ["herdr-app", "do", "tab.new"] and json.loads(c[3])["space"] == "sp-existing" for c in calls))

            # With valid leader_other_space -> must reuse & call agent.focus(t12)
            calls.clear()
            with mock.patch.object(self.orch, "_load_json", side_effect=fake_load), \
                 mock.patch.object(self.orch, "_hc_live_terminals", return_value=[leader_other_space]), \
                 mock.patch.object(self.orch, "_run_cmd", side_effect=fake_run), \
                 mock.patch.object(self.orch, "_log_event"):
                self.assertEqual(self.orch.cmd_leader_start(ns), 0)
            self.assertTrue(any(c[:3] == ["herdr-app", "do", "agent.focus"] and json.loads(c[3])["terminal"] == "t12" for c in calls))


class TestProviderIndependenceSixCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.orch = _load_orch()

    def test_all_six_provider_scenarios_mocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rfile = Path(tmp) / "roles.json"
            with mock.patch.object(roles, "REGISTRY_FILE", rfile):
                # 1. Codex-only user: can map worker roles to codex
                roles.set_role_provider("frontend-developer", "codex", project="codex-only-proj")
                backend, _, prov1, _ = self.orch._resolve_worker_backend("frontend-developer", "codex-only-proj")
                self.assertEqual((backend, prov1), ("codex-worker", "codex"))

                # 2. Antigravity-only user: can map worker roles to antigravity
                roles.set_role_provider("backend-developer", "antigravity", project="agy-only-proj")
                backend2, _, prov2, _ = self.orch._resolve_worker_backend("backend-developer", "agy-only-proj")
                self.assertEqual((backend2, prov2), ("agy-worker", "antigravity"))

                # 3. Both providers: default mix works (backend->codex, frontend->antigravity)
                b_be, _, p_be, _ = self.orch._resolve_worker_backend("backend-developer", "dual-proj")
                b_fe, _, p_fe, _ = self.orch._resolve_worker_backend("frontend-developer", "dual-proj")
                self.assertEqual((b_be, p_be, b_fe, p_fe), ("codex-worker", "codex", "agy-worker", "antigravity"))

                # 4. No provider installed: doctor reports WARNING cleanly (no crash)
                with mock.patch("shutil.which", side_effect=lambda name: None if name in ("agy", "codex", "claude") else "/usr/bin/" + name):
                    import io, contextlib
                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        self.orch.cmd_doctor(mock.MagicMock(json=True))
                    doc = json.loads(buf.getvalue())
                    prov_check = next(c for c in doc["checks"] if c["check"] == "AI CLI Providers")
                    self.assertEqual(prov_check["status"], "WARNING")
                    self.assertEqual(prov_check["detail"], "none detected")

                # 5. Unauthenticated provider (claude) rejected cleanly
                with self.assertRaises(ValueError):
                    self.orch._resolve_worker_backend("backend-developer", "dual-proj", provider_override="claude")

                # 6. Non-existent provider rejected cleanly
                with self.assertRaises(ValueError):
                    self.orch._resolve_worker_backend("backend-developer", "dual-proj", provider_override="unknown-cli")


if __name__ == "__main__":
    unittest.main()
