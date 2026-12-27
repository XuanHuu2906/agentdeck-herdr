"""Clean-environment installer, updater, and uninstaller lifecycle tests."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _isolated_env(base: Path, *, extra_path: str | None = None) -> dict[str, str]:
    env = {
        "HOME": str(base / "home"),
        "XDG_CONFIG_HOME": str(base / "xdg_config"),
        "XDG_DATA_HOME": str(base / "xdg_data"),
        "XDG_STATE_HOME": str(base / "xdg_state"),
        "XDG_CACHE_HOME": str(base / "xdg_cache"),
        "HERDR_APP_HOME": str(base / "herdr_app"),
        "PATH": extra_path if extra_path is not None else os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": "C.UTF-8",
    }
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    return env


class TestInstallerLifecycle(unittest.TestCase):
    def test_dry_run_and_check_do_not_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            env = _isolated_env(base)
            r_chk = subprocess.run([str(REPO_ROOT / "install.sh"), "--check"], env=env, capture_output=True, text=True)
            self.assertEqual(r_chk.returncode, 0, r_chk.stderr + r_chk.stdout)
            r_dry = subprocess.run([str(REPO_ROOT / "install.sh"), "--dry-run"], env=env, capture_output=True, text=True)
            self.assertEqual(r_dry.returncode, 0, r_dry.stderr + r_dry.stdout)
            self.assertFalse((base / "xdg_config" / "agentdeck").exists())
            self.assertFalse((base / "home" / ".local" / "bin" / "agentdeck").exists())

    def test_missing_python_and_missing_git_fail_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            min_bin = base / "min_bin"
            min_bin.mkdir()
            for util in ("dirname", "tr", "uname", "awk"):
                src = shutil.which(util)
                if src:
                    (min_bin / util).symlink_to(src)
            env = _isolated_env(base, extra_path=str(min_bin))
            res = subprocess.run(["/usr/bin/bash", str(REPO_ROOT / "install.sh"), "--check"], env=env, capture_output=True, text=True)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("python3 not found", res.stdout)
            self.assertIn("git not found", res.stdout)

    def test_fresh_install_idempotent_update_delete_clone_and_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            # Test path with spaces and Unicode (Vietnamese)
            work = base / "thư mục thử nghiệm"
            clone_copy = work / "agentdeck clone"
            work.mkdir(parents=True)
            shutil.copytree(REPO_ROOT, clone_copy, ignore=shutil.ignore_patterns(".git", "dist", "__pycache__"))
            env = _isolated_env(work)

            # Pre-create a third-party Herdr layout to ensure installer & uninstaller preserve it
            third_party = Path(env["HERDR_APP_HOME"]) / "layouts" / "custom-user-layout.json"
            third_party.parent.mkdir(parents=True, exist_ok=True)
            third_party.write_text('{"title":"User Custom"}\n', encoding="utf-8")

            # 1. Fresh install
            r1 = subprocess.run([str(clone_copy / "install.sh"), "--yes", "--no-switch-layout"], env=env, capture_output=True, text=True)
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            cli = Path(env["HOME"]) / ".local" / "bin" / "agentdeck"
            self.assertTrue(cli.is_file())
            self.assertTrue(third_party.is_file())

            # Customize config.json and verify reinstall + update preserve it
            cfg_file = Path(env["XDG_CONFIG_HOME"]) / "agentdeck" / "config.json"
            cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
            self.assertFalse(cfg["git_policy"]["auto_commit"])
            cfg["limits"]["max_active_agents"] = 3
            cfg_file.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

            # 2. Reinstall (idempotent)
            r2 = subprocess.run([str(clone_copy / "install.sh"), "--yes", "--no-switch-layout"], env=env, capture_output=True, text=True)
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
            self.assertEqual(json.loads(cfg_file.read_text())["limits"]["max_active_agents"], 3)

            # 3. Update
            r_up = subprocess.run([str(clone_copy / "update.sh")], env=env, capture_output=True, text=True)
            self.assertEqual(r_up.returncode, 0, r_up.stderr + r_up.stdout)
            self.assertEqual(json.loads(cfg_file.read_text())["limits"]["max_active_agents"], 3)

            # 4. Delete clone directory -> installed CLI must STILL work!
            shutil.rmtree(clone_copy)
            r_ver = subprocess.run([str(cli), "--version"], env=env, capture_output=True, text=True)
            self.assertEqual(r_ver.returncode, 0, r_ver.stderr)
            self.assertIn("0.1.0-beta", r_ver.stdout)

            # 5. Uninstall (keep-data default) preserves config, memory & third-party Herdr files
            r_un_dry = subprocess.run([str(REPO_ROOT / "uninstall.sh"), "--dry-run"], env=env, capture_output=True, text=True)
            self.assertEqual(r_un_dry.returncode, 0)
            self.assertTrue(cli.is_file())

            r_un = subprocess.run([str(REPO_ROOT / "uninstall.sh")], env=env, capture_output=True, text=True)
            self.assertEqual(r_un.returncode, 0, r_un.stderr + r_un.stdout)
            self.assertFalse(cli.exists())
            self.assertTrue(cfg_file.is_file())
            self.assertTrue(third_party.is_file())

            # 6. Reinstall after uninstall + safe --purge --yes in disposable env
            r_re = subprocess.run([str(REPO_ROOT / "install.sh"), "--yes", "--no-switch-layout"], env=env, capture_output=True, text=True)
            self.assertEqual(r_re.returncode, 0, r_re.stderr + r_re.stdout)
            r_purge = subprocess.run([str(REPO_ROOT / "uninstall.sh"), "--purge", "--yes"], env=env, capture_output=True, text=True)
            self.assertEqual(r_purge.returncode, 0, r_purge.stderr + r_purge.stdout)
            self.assertFalse(cfg_file.exists())
            self.assertTrue(third_party.is_file())

    def test_installer_rejects_symlink_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            env = _isolated_env(base)
            outside = base / "outside"
            outside.mkdir()
            Path(env["XDG_CONFIG_HOME"]).mkdir(parents=True, exist_ok=True)
            (Path(env["XDG_CONFIG_HOME"]) / "agentdeck").symlink_to(outside)
            res = subprocess.run([str(REPO_ROOT / "install.sh"), "--yes", "--no-switch-layout"], env=env, capture_output=True, text=True)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("symlink", res.stderr.lower())


if __name__ == "__main__":
    unittest.main()
