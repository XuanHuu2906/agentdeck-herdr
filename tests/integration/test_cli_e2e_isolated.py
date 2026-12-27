"""Isolated end-to-end CLI integration tests using a clean temporary HOME."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestInstalledCliEndToEnd(unittest.TestCase):
    def test_full_cli_workflow_in_clean_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            env = {
                "HOME": str(base / "home"),
                "XDG_CONFIG_HOME": str(base / "cfg"),
                "XDG_DATA_HOME": str(base / "data"),
                "XDG_STATE_HOME": str(base / "state"),
                "XDG_CACHE_HOME": str(base / "cache"),
                "HERDR_APP_HOME": str(base / "herdr"),
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "LANG": "C.UTF-8",
            }
            Path(env["HOME"]).mkdir(parents=True)

            # Install into isolated HOME
            r_in = subprocess.run([str(REPO_ROOT / "install.sh"), "--yes", "--no-switch-layout"], env=env, capture_output=True, text=True)
            self.assertEqual(r_in.returncode, 0, r_in.stderr + r_in.stdout)
            cli = str(Path(env["HOME"]) / ".local" / "bin" / "agentdeck")

            # Create a synthetic demo project
            proj = base / "atlas-api"
            proj.mkdir()
            subprocess.run(["git", "-C", str(proj), "init", "-b", "main"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(proj), "config", "user.name", "Example User"], check=True)
            subprocess.run(["git", "-C", str(proj), "config", "user.email", "example@localhost"], check=True)
            (proj / "pyproject.toml").write_text('[project]\nname = "atlas-api"\n')
            (proj / "README.md").write_text("# Atlas API\n")
            subprocess.run(["git", "-C", str(proj), "add", "."], check=True)
            subprocess.run(["git", "-C", str(proj), "commit", "-m", "chore: initial"], check=True, capture_output=True)

            # 1. --help, --version, doctor --json
            self.assertEqual(subprocess.run([cli, "--help"], env=env, capture_output=True).returncode, 0)
            self.assertEqual(subprocess.run([cli, "--version"], env=env, capture_output=True).returncode, 0)
            doc = subprocess.run([cli, "doctor", "--json"], env=env, capture_output=True, text=True)
            doc_data = json.loads(doc.stdout)
            self.assertIn("checks", doc_data)

            # 2. Register project & discovery
            reg = subprocess.run([cli, "project", "register", str(proj), "--profile", "balanced"], env=env, capture_output=True, text=True)
            self.assertEqual(reg.returncode, 0, reg.stderr + reg.stdout)
            reg_data = json.loads(reg.stdout)
            self.assertTrue(reg_data["ok"])
            self.assertIn("Python", reg_data["discovery"]["languages"])

            # 3. Roles & Tasks
            rl = json.loads(subprocess.run([cli, "role", "list"], env=env, capture_output=True, text=True, check=True).stdout)
            self.assertEqual(len(rl["roles"]), 8)
            tc = json.loads(subprocess.run(
                [cli, "task", "create", "--project", "atlas-api", "--title", "Add health route", "--description", "Implement GET /health"],
                env=env, capture_output=True, text=True, check=True,
            ).stdout)
            self.assertTrue(tc["ok"])

            # 4. Memory update & show
            mu = json.loads(subprocess.run(
                [cli, "memory", "update", "atlas-api", "--last-session", "Completed initial setup", "--progress", "Step 1 done"],
                env=env, capture_output=True, text=True, check=True,
            ).stdout)
            self.assertTrue(mu["ok"])
            ms = json.loads(subprocess.run([cli, "memory", "show", "atlas-api"], env=env, capture_output=True, text=True, check=True).stdout)
            self.assertIn("Completed initial setup", ms["last_session"])

            # 5. Opt-in Auto Local Commit & verify memory records commit hash
            subprocess.run([cli, "project", "set-git-policy", "atlas-api", "--auto-commit", "true"], env=env, check=True, capture_output=True)
            subprocess.run([cli, "git", "snapshot", "atlas-api"], env=env, check=True, capture_output=True)
            (proj / "README.md").write_text("# Atlas API\nUpdated.\n")
            gc = json.loads(subprocess.run(
                [cli, "git", "commit", "atlas-api", "--test-status", "passed", "--message", "docs(readme): update overview", "--files", "README.md"],
                env=env, capture_output=True, text=True, check=True,
            ).stdout)
            self.assertTrue(gc["ok"])
            self.assertFalse(gc["pushed"])
            ms2 = json.loads(subprocess.run([cli, "memory", "show", "atlas-api"], env=env, capture_output=True, text=True, check=True).stdout)
            self.assertEqual(ms2["last_commit"]["commit_hash"], gc["commit_hash"])

            # 6. Remove project from registry (source code untouched)
            rm = json.loads(subprocess.run([cli, "project", "remove", "atlas-api"], env=env, capture_output=True, text=True, check=True).stdout)
            self.assertTrue(rm["ok"])
            self.assertTrue((proj / "README.md").is_file())


if __name__ == "__main__":
    unittest.main()
