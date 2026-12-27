"""Phase 3.3 — Metadata-only Automatic Project Discovery with mtime caching."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from .storage import FORBIDDEN_SECRET_FILENAMES, SCHEMA_VERSION

SKIP_DIRS = frozenset(
    {
        "node_modules", ".git", "target", "dist", "build", ".venv", "venv",
        "__pycache__", ".mypy_cache", ".pytest_cache", ".next", ".nuxt",
        "checkpoints", "datasets", "data", ".idea", ".gradle", "coverage",
    }
)

METADATA_FILES = frozenset(
    {
        "package.json", "pom.xml", "build.gradle", "build.gradle.kts",
        "pyproject.toml", "requirements.txt", "Dockerfile",
        "compose.yaml", "compose.yml", "docker-compose.yml", "docker-compose.yaml",
        "README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md",
        "vite.config.ts", "vite.config.js", "next.config.js", "next.config.mjs", "next.config.ts",
        "tsconfig.json", "pytest.ini", "jest.config.js", "jest.config.ts", "vitest.config.ts",
    }
)


def _safe_read_small(path: Path, max_bytes: int = 65536) -> str:
    if path.name.lower() in FORBIDDEN_SECRET_FILENAMES or path.name.startswith(".env"):
        return ""
    try:
        if path.stat().st_size > max_bytes:
            with path.open("rb") as fh:
                return fh.read(max_bytes).decode("utf-8", errors="ignore")
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def compute_metadata_fingerprint(root: Path, *, max_depth: int = 3) -> dict[str, float]:
    fp: dict[str, float] = {}
    root_res = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root_res):
        rel_dir = Path(dirpath).relative_to(root_res)
        depth = 0 if str(rel_dir) == "." else len(rel_dir.parts)
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".env")]
        if depth >= max_depth:
            dirnames[:] = []
        for fn in filenames:
            if fn in METADATA_FILES or fn.endswith((".yml", ".yaml")) and ".github" in rel_dir.parts:
                p = Path(dirpath) / fn
                try:
                    fp[str(p.relative_to(root_res))] = round(p.stat().st_mtime, 3)
                except OSError:
                    pass
    return fp


def discover_project(root: Path, *, cached: dict[str, Any] | None = None) -> dict[str, Any]:
    """Inspects project metadata without executing scripts, installing deps, or reading secrets."""
    root_res = root.resolve()
    fp = compute_metadata_fingerprint(root_res)
    if cached and cached.get("fingerprint") == fp and cached.get("schema_version") == SCHEMA_VERSION:
        return {**cached, "cache_hit": True}

    languages: set[str] = set()
    frameworks: set[str] = set()
    pkg_managers: set[str] = set()
    build_tools: set[str] = set()
    test_commands: list[str] = []
    lint_commands: list[str] = []
    databases: set[str] = set()
    messaging: set[str] = set()
    backend_dirs: set[str] = set()
    frontend_dirs: set[str] = set()
    ml_dirs: set[str] = set()
    services: set[str] = set()
    docs: list[str] = []
    has_docker = False
    has_compose = False

    def _scan_text_for_infra(text: str) -> None:
        low = text.lower()
        if "postgres" in low or "postgresql" in low:
            databases.add("PostgreSQL")
        if "mysql" in low or "mariadb" in low:
            databases.add("MySQL")
        if "mongo" in low:
            databases.add("MongoDB")
        if "redis" in low:
            databases.add("Redis")
        if "kafka" in low:
            messaging.add("Kafka")
        if "rabbitmq" in low or "amqp" in low:
            messaging.add("RabbitMQ")

    for rel_str in sorted(fp.keys()):
        p = root_res / rel_str
        parent_rel = str(Path(rel_str).parent)
        name = p.name

        if name in ("README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            docs.append(rel_str)
            continue

        text = _safe_read_small(p)
        if not text:
            continue
        _scan_text_for_infra(text)

        if name == "package.json":
            languages.add("JavaScript")
            pkg_managers.add("npm")
            try:
                pkg = json.loads(text)
            except json.JSONDecodeError:
                pkg = {}
            deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
            scripts = pkg.get("scripts") or {}
            if "typescript" in deps or (p.parent / "tsconfig.json").exists():
                languages.add("TypeScript")
            if "react" in deps:
                frameworks.add("React")
                frontend_dirs.add(parent_rel)
            if "next" in deps:
                frameworks.add("Next.js")
                frontend_dirs.add(parent_rel)
            if "vue" in deps:
                frameworks.add("Vue")
                frontend_dirs.add(parent_rel)
            if "vite" in deps:
                build_tools.add("Vite")
                frontend_dirs.add(parent_rel)
            if "express" in deps:
                frameworks.add("Express")
                backend_dirs.add(parent_rel)
            if "@nestjs/core" in deps:
                frameworks.add("NestJS")
                backend_dirs.add(parent_rel)
            if "test" in scripts:
                test_commands.append(f"npm test (in {parent_rel})")
            if "lint" in scripts:
                lint_commands.append(f"npm run lint (in {parent_rel})")
            if "build" in scripts:
                build_tools.add("npm build")
            if pkg.get("workspaces"):
                services.add("monorepo-workspaces")

        elif name == "pom.xml":
            languages.add("Java")
            build_tools.add("Maven")
            pkg_managers.add("Maven")
            backend_dirs.add(parent_rel)
            if "spring-boot" in text.lower():
                frameworks.add("Spring Boot")
            test_commands.append(f"mvn test (in {parent_rel})")
            if parent_rel != ".":
                services.add(parent_rel)

        elif name in ("build.gradle", "build.gradle.kts"):
            languages.add("Java")
            build_tools.add("Gradle")
            pkg_managers.add("Gradle")
            backend_dirs.add(parent_rel)
            if "spring-boot" in text.lower() or "org.springframework.boot" in text:
                frameworks.add("Spring Boot")
            test_commands.append(f"./gradlew test (in {parent_rel})")
            if parent_rel != ".":
                services.add(parent_rel)

        elif name in ("pyproject.toml", "requirements.txt"):
            languages.add("Python")
            pkg_managers.add("pip/pyproject")
            low = text.lower()
            if "fastapi" in low:
                frameworks.add("FastAPI")
                backend_dirs.add(parent_rel)
            if any(k in low for k in ("torch", "tensorflow", "scikit-learn", "transformers", "xgboost", "lightgbm")):
                frameworks.add("Machine Learning")
                ml_dirs.add(parent_rel)
            if "pytest" in low or (p.parent / "pytest.ini").exists():
                test_commands.append(f"pytest (in {parent_rel})")

        elif name == "Dockerfile":
            has_docker = True
            build_tools.add("Docker")
            if parent_rel != ".":
                services.add(parent_rel)

        elif name in ("compose.yaml", "compose.yml", "docker-compose.yml", "docker-compose.yaml"):
            has_compose = True
            build_tools.add("Docker Compose")

    # Classify overall project type conservatively without guessing
    if len(services) >= 2 or (has_compose and len(backend_dirs) >= 2):
        project_type = "microservices/monorepo"
    elif backend_dirs and frontend_dirs:
        project_type = "fullstack"
    elif ml_dirs:
        project_type = "ml"
    elif backend_dirs:
        project_type = "backend"
    elif frontend_dirs:
        project_type = "frontend"
    elif languages:
        project_type = "application"
    else:
        project_type = "unknown"

    return {
        "schema_version": SCHEMA_VERSION,
        "discovered_ms": int(time.time() * 1000),
        "cache_hit": False,
        "fingerprint": fp,
        "project_type": project_type,
        "languages": sorted(languages),
        "frameworks": sorted(frameworks),
        "package_managers": sorted(pkg_managers),
        "build_tools": sorted(build_tools),
        "test_commands": sorted(set(test_commands)),
        "lint_commands": sorted(set(lint_commands)),
        "backend_dirs": sorted(backend_dirs),
        "frontend_dirs": sorted(frontend_dirs),
        "ml_dirs": sorted(ml_dirs),
        "databases": sorted(databases),
        "messaging": sorted(messaging),
        "service_boundaries": sorted(services),
        "docker": {"dockerfile": has_docker, "compose": has_compose},
        "documentation": docs,
    }
