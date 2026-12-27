"""Unit tests for persistent Leader bootstrap policy, Delegation Mode, and technical CLI guardrails."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orch_lib import memory, roles

REPO_ROOT = Path(__file__).resolve().parents[2]
ORCH_PATH = REPO_ROOT / "orchestrator" / "launchers" / "agentdeck-orch"
GUARD_DIR = REPO_ROOT / "orchestrator" / "launchers" / "leader-guard"


def _load_orch():
    loader = importlib.machinery.SourceFileLoader("agentdeck_orch_del", str(ORCH_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class TestManagedDelegationAndGuardrails(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.orch = _load_orch()

    def test_leader_guard_blocks_direct_cli_and_logs_event(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "orch.jsonl"
            env = dict(os.environ)
            env.update({
                "PATH": f"{GUARD_DIR}:{env.get('PATH', '')}",
                "AGENTDECK_ROLE": "leader",
                "AGENTDECK_PROJECT": "demo-proj",
                "AGENTDECK_ORCH_BIN": "/usr/local/bin/agentdeck",
                "AGENTDECK_ORCH_LOG": str(log_file),
                "HC_TERMINAL_ID": "t99",
            })
            env.pop("AGENTDECK_ALLOW_DIRECT_CLI", None)

            for cli in ("codex", "agy"):
                proc = subprocess.run(
                    [str(GUARD_DIR / cli), "exec", "do something"],
                    capture_output=True,
                    text=True,
                    env=env,
                    check=False,
                )
                self.assertEqual(proc.returncode, 126, f"{cli} guard should block with exit 126")
                self.assertIn("BLOCKED", proc.stderr)
                self.assertIn("worker start demo-proj", proc.stderr)

            events = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertEqual(len(events), 2)
            self.assertEqual({e["cli"] for e in events}, {"codex", "agy"})
            self.assertTrue(all(e["event"] == "direct_cli_blocked" for e in events))

    def test_leader_guard_passes_through_when_not_leader(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_bin = Path(tmp) / "fakebin"
            fake_bin.mkdir()
            fake_codex = fake_bin / "codex"
            fake_codex.write_text("#!/usr/bin/env bash\necho PASSTHROUGH:$*\n", encoding="utf-8")
            fake_codex.chmod(0o755)
            env = {
                "PATH": f"{GUARD_DIR}:{fake_bin}:/usr/bin:/bin",
            }
            proc = subprocess.run(
                [str(GUARD_DIR / "codex"), "--version"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertIn("PASSTHROUGH:--version", proc.stdout)

    def test_delegation_mode_persistence_and_project_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            p1 = tmp_path / "proj-alpha"
            p2 = tmp_path / "proj-beta"
            p1.mkdir()
            p2.mkdir()
            # Pre-existing AGENTS.md in repo must NEVER be touched
            (p1 / "AGENTS.md").write_text("# Custom Repo Agents\n", encoding="utf-8")

            with mock.patch.object(memory, "PROJECTS_MEM_ROOT", tmp_path / "mem"):
                memory.set_project_delegation_policy("proj-alpha", p1, delegation_mode="delegate-first", implementation_provider="codex")
                memory.set_project_delegation_policy("proj-beta", p2, delegation_mode="review-only", implementation_provider="antigravity")

                pol1 = memory.get_project_delegation_policy("proj-alpha", p1, {"default_delegation_mode": "auto"})
                pol2 = memory.get_project_delegation_policy("proj-beta", p2, {"default_delegation_mode": "auto"})
                self.assertEqual(pol1, {"delegation_mode": "delegate-first", "implementation_provider": "codex"})
                self.assertEqual(pol2, {"delegation_mode": "review-only", "implementation_provider": "antigravity"})
                # Repo AGENTS.md untouched
                self.assertEqual((p1 / "AGENTS.md").read_text(encoding="utf-8"), "# Custom Repo Agents\n")

    def test_leader_bootstrap_prompt_and_argv_injection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            proj_dir = tmp_path / "app"
            proj_dir.mkdir()
            (proj_dir / "AGENTS.md").write_text("# Keep Me\n", encoding="utf-8")
            with mock.patch.object(memory, "PROJECTS_MEM_ROOT", tmp_path / "mem"), \
                 mock.patch.object(roles, "REGISTRY_FILE", tmp_path / "roles.json"):
                prompt = self.orch._build_leader_bootstrap_prompt(
                    {},
                    project="app",
                    proj_path=proj_dir,
                    profile="balanced",
                    delegation_mode="delegate-first",
                    impl_provider="codex",
                    orch_bin="/usr/local/bin/agentdeck",
                )
                self.assertIn("Delegation Mode: delegate-first", prompt)
                self.assertIn("Default Implementation Provider: codex", prompt)
                self.assertIn("NEVER invoke `codex`, `codex exec`", prompt)
                self.assertIn("worker start app", prompt)
                # Saved in AgentDeck memory dir, NOT inside user repo
                pid = memory.stable_project_id(proj_dir)
                self.assertTrue((tmp_path / "mem" / pid / "leader-bootstrap.md").is_file())
                self.assertEqual((proj_dir / "AGENTS.md").read_text(encoding="utf-8"), "# Keep Me\n")

                argv, guard_active = self.orch._build_leader_argv(
                    {},
                    project="app",
                    proj_path=proj_dir,
                    profile="balanced",
                    delegation_mode="delegate-first",
                    impl_provider="codex",
                    orch_bin="/usr/local/bin/agentdeck",
                    bootstrap_prompt=prompt,
                )
                self.assertTrue(guard_active)
                self.assertEqual(argv[0], "env")
                self.assertIn("AGENTDECK_ROLE=leader", argv)
                self.assertIn("AGENTDECK_DELEGATION_MODE=delegate-first", argv)
                self.assertTrue(any(arg == "agy" or arg.endswith("/agy") for arg in argv))
                self.assertIn("-i", argv)

    def test_leader_only_blocks_worker_and_profiles_enforce_slots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            proj_dir = tmp_path / "demo"
            proj_dir.mkdir()
            cfg = {
                "default_profile": "balanced",
                "default_delegation_mode": "auto",
                "limits": {"max_active_agents": 4, "max_active_projects": 2, "max_workers_per_project": 2},
                "memory_guard": {"min_available_ram_mb": 128, "max_swap_used_percent": 99, "max_psi_some_avg10": 99.0},
                "queue": {"ttl_seconds": 600},
                "mcp": {"auto_reporting": False},
                "orchestrator_log": str(tmp_path / "orch.jsonl"),
            }
            projects_doc = {"projects": {"demo": {"name": "demo", "path": str(proj_dir), "space_name": "demo", "profile": "balanced"}}}
            queue_doc = {"queue": []}
            live_leader = {
                "address": "t10",
                "state": "live",
                "parent": None,
                "cwd": str(proj_dir),
                "status": "idle",
                "labels": {"herdr.orch.managed": "1", "herdr.orch.role": "leader", "herdr.orch.project": "demo"},
            }
            live_worker_1 = {
                "address": "t11",
                "state": "live",
                "parent": "t10",
                "cwd": str(proj_dir),
                "status": "working",
                "labels": {"herdr.orch.managed": "1", "herdr.orch.role": "backend-developer", "herdr.orch.provider": "codex", "herdr.orch.project": "demo", "herdr.orch.task_id": "t-1"},
            }

            def fake_load(path, default):
                if path == self.orch.PROJECTS_FILE:
                    return projects_doc
                if path == self.orch.QUEUE_FILE:
                    return queue_doc
                if path == self.orch.COMPLETED_FILE:
                    return {"completed": {}}
                return self.orch._orig_load(path, default)

            def fake_save(path, data):
                if path == self.orch.QUEUE_FILE:
                    queue_doc["queue"] = data["queue"]

            self.orch._orig_load = self.orch._load_json
            with mock.patch.object(memory, "PROJECTS_MEM_ROOT", tmp_path / "mem"), \
                 mock.patch.object(roles, "REGISTRY_FILE", tmp_path / "roles.json"), \
                 mock.patch.object(self.orch, "_load_json", side_effect=fake_load), \
                 mock.patch.object(self.orch, "_save_json", side_effect=fake_save), \
                 mock.patch.object(self.orch, "_verify_mcp_security"), \
                 mock.patch.object(self.orch, "_read_memory_info", return_value={"mem_total_mb": 16000, "mem_available_mb": 8000, "swap_used_percent": 10, "psi_some_avg10": 0.1}):

                # 1. leader-only rejects worker with rc=3
                memory.set_project_delegation_policy("demo", proj_dir, delegation_mode="leader-only")
                with mock.patch.object(self.orch, "_hc_live_terminals", return_value=[live_leader]):
                    rc, res = self.orch._spawn_worker_internal(
                        cfg, project="demo", role="backend-developer", parent="t10", task="code", task_id="t-lo", profile="balanced"
                    )
                    self.assertEqual(rc, 3)
                    self.assertIn("delegation_mode_disallows_worker", res["error"])

                # 2. Eco rejects worker even in delegate-first mode
                memory.set_project_delegation_policy("demo", proj_dir, delegation_mode="delegate-first", implementation_provider="codex")
                with mock.patch.object(self.orch, "_hc_live_terminals", return_value=[live_leader]):
                    rc, res = self.orch._spawn_worker_internal(
                        cfg, project="demo", role="backend-developer", parent="t10", task="code", task_id="t-eco", profile="eco"
                    )
                    self.assertEqual(rc, 3)
                    self.assertIn("profile_disallows_worker", res["error"])

                # 3. Balanced with 1 active worker queues 2nd worker (rc=2)
                with mock.patch.dict(os.environ, {"AGENTDECK_NO_QUEUE_WATCHER": "1"}), \
                     mock.patch.object(self.orch, "_hc_live_terminals", return_value=[live_leader, live_worker_1]):
                    rc, res = self.orch._spawn_worker_internal(
                        cfg, project="demo", role="frontend-developer", parent="t10", task="ui", task_id="t-2", profile="balanced"
                    )
                    self.assertEqual(rc, 2)
                    self.assertTrue(res["queued"])
                    self.assertEqual(len(queue_doc["queue"]), 1)

                # 4. Performance with 1 active worker spawns 2nd worker and verifies via hc get
                def fake_run(cmd, timeout_s=15.0):
                    if cmd[:2] == ["hc", "run"]:
                        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"address": "t12", "parent": "t10"}), stderr="")
                    if cmd[:2] == ["hc", "get"]:
                        return subprocess.CompletedProcess(
                            cmd, 0,
                            stdout=json.dumps({
                                "address": "t12",
                                "parent": "t10",
                                "state": "live",
                                "cwd": str(proj_dir),
                                "labels": {
                                    "herdr.orch.managed": "1",
                                    "herdr.orch.role": "frontend-developer",
                                    "herdr.orch.provider": "codex",
                                    "herdr.orch.project": "demo",
                                    "herdr.orch.task_id": "t-perf-2",
                                },
                            }),
                            stderr="",
                        )
                    return subprocess.CompletedProcess(cmd, 0, stdout="{}", stderr="")

                with mock.patch.object(self.orch, "_hc_live_terminals", return_value=[live_leader, live_worker_1]), \
                     mock.patch.object(self.orch, "_run_cmd", side_effect=fake_run):
                    rc, res = self.orch._spawn_worker_internal(
                        cfg, project="demo", role="frontend-developer", parent="t10", task="ui", task_id="t-perf-2", profile="performance"
                    )
                    self.assertEqual(rc, 0)
                    self.assertEqual(res["provider"], "codex")  # honored implementation_provider=codex!
                    self.assertTrue(res["verified"])

    def test_queue_lock_prevents_duplicate_dispatch_and_watcher_drains_on_event(self) -> None:
        import threading

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            qfile = tmp_path / "queue.json"
            qfile.write_text(json.dumps({
                "queue": [{
                    "queue_id": "q-1",
                    "project": "demo",
                    "role": "backend-developer",
                    "parent": "t10",
                    "task_id": "t-auto-1",
                    "profile": "balanced",
                    "allow_override": False,
                    "task": "hello",
                    "reason": "limit",
                    "created_ms": 1,
                    "expires_ms": 9999999999999,
                }]
            }), encoding="utf-8")

            spawn_calls: list[str] = []

            def fake_spawn(cfg, **kwargs):
                spawn_calls.append(kwargs["task_id"])
                return 0, {"ok": True, "worker": {"address": "t55"}}

            cfg = {"queue": {"ttl_seconds": 60}, "orchestrator_log": str(tmp_path / "orch.jsonl")}
            with mock.patch.object(self.orch, "QUEUE_FILE", qfile), \
                 mock.patch.object(self.orch, "_is_completed", return_value=False), \
                 mock.patch.object(self.orch, "_spawn_worker_internal", side_effect=fake_spawn):
                # 1. Concurrent dispatch calls must serialize via flock and dispatch ONLY ONCE
                results = []
                threads = [
                    threading.Thread(target=lambda: results.append(self.orch._dispatch_queue_internal(cfg)))
                    for _ in range(4)
                ]
                for th in threads:
                    th.start()
                for th in threads:
                    th.join()
                self.assertEqual(spawn_calls, ["t-auto-1"])
                self.assertEqual(sum(len(r["dispatched"]) for r in results), 1)
                self.assertEqual(json.loads(qfile.read_text(encoding="utf-8"))["queue"], [])

                # 2. Event-driven `queue watch` reacts to a finished event from `hc events` and exits cleanly
                qfile.write_text(json.dumps({
                    "queue": [{
                        "queue_id": "q-2",
                        "project": "demo",
                        "role": "backend-developer",
                        "parent": "t10",
                        "task_id": "t-auto-2",
                        "profile": "balanced",
                        "allow_override": False,
                        "task": "hello 2",
                        "reason": "limit",
                        "created_ms": 1,
                        "expires_ms": 9999999999999,
                    }]
                }), encoding="utf-8")
                fake_hc = tmp_path / "hc"
                fake_hc.write_text(
                    "#!/usr/bin/env bash\n"
                    "if [[ \"$1\" == \"events\" ]]; then\n"
                    "  echo '{\"terminal\":\"t11\",\"state\":\"finished\",\"reason\":\"killed\"}'\n"
                    "  sleep 0.2\n"
                    "else\n"
                    "  echo '{\"terminals\":[]}'\n"
                    "fi\n",
                    encoding="utf-8",
                )
                fake_hc.chmod(0o755)
                with mock.patch.object(self.orch, "_resolve_bin", return_value=str(fake_hc)):
                    wres = self.orch._run_queue_watch(cfg)
                    self.assertEqual(wres["status"], "stopped")
                    self.assertEqual(wres["dispatched"], 1)
                    self.assertEqual(spawn_calls, ["t-auto-1", "t-auto-2"])
                    self.assertEqual(json.loads(qfile.read_text(encoding="utf-8"))["queue"], [])


if __name__ == "__main__":
    unittest.main()
