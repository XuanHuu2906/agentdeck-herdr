#!/usr/bin/env python3
"""AgentDeck Free — Deterministic Bilingual Task Classifier (EN/VI).

Standalone Python 3.10+ stdlib script. Reads bounded JSON from stdin and emits
a structured classification recommendation on stdout. No network, no file writes.
"""

from __future__ import annotations

import json
import re
import sys
from typing import Any

SCHEMA_VERSION = "1.0"
MAX_INPUT_BYTES = 65536
MAX_TEXT_CHARS = 16000

TASK_TYPES = (
    "question",
    "explanation",
    "small_fix",
    "feature_implementation",
    "refactoring",
    "architecture_design",
    "code_review",
    "testing",
    "debugging",
    "devops",
    "ml_data",
    "documentation",
    "project_continuation",
)

# Whole-word / phrase regex patterns to avoid short-substring false positives.
OBJECTIVE_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "project_continuation",
        re.compile(
            r"(?i)(?:\b(?:continue|resume|pick\s+up|last\s+session|next\s+phase)\b"
            r"|tiếp\s+tục|hôm\s+qua|phiên\s+trước|phase\s+tiếp)"
        ),
        "continuation intent detected",
    ),
    (
        "code_review",
        re.compile(
            r"(?i)(?:\b(?:code\s+review|review\s+(?:the\s+)?(?:diff|pr|pull\s+request|changes|code)|audit\s+code)\b"
            r"|đánh\s+giá\s+code|kiểm\s+tra\s+diff|review\s+code)"
        ),
        "code review intent detected",
    ),
    (
        "devops",
        re.compile(
            r"(?i)(?:\b(?:docker|dockerfile|docker[\s-]compose|ci/cd|github\s+actions|kubernetes|k8s|helm|terraform|deploy(?:ment)?)\b"
            r"|triển\s+khai\s+hạ\s+tầng)"
        ),
        "devops/infrastructure keywords detected",
    ),
    (
        "ml_data",
        re.compile(
            r"(?i)(?:\b(?:machine\s+learning|deep\s+learning|ml\s+pipeline|training\s+(?:loop|script|pipeline)|dataset|inference|fine[\s-]tune|hyperparameter|pytorch|tensorflow|scikit[\s-]learn)\b"
            r"|huấn\s+luyện\s+mô\s+hình|dữ\s+liệu\s+huấn\s+luyện)"
        ),
        "ML/data pipeline keywords detected",
    ),
    (
        "architecture_design",
        re.compile(
            r"(?i)(?:\b(?:architect(?:ure)?|system\s+design|design\s+(?:the\s+)?(?:system|api|schema|boundaries)|rfc)\b"
            r"|kiến\s+trúc|thiết\s+kế\s+hệ\s+thống)"
        ),
        "architecture/design intent detected",
    ),
    (
        "refactoring",
        re.compile(
            r"(?i)(?:\b(?:refactor(?:ing)?|restructure|decouple|extract\s+module)\b"
            r"|tái\s+cấu\s+trúc)"
        ),
        "refactoring intent detected",
    ),
    (
        "feature_implementation",
        re.compile(
            r"(?i)(?:\b(?:implement|add\s+(?:a\s+|an\s+|the\s+)?(?:new\s+)?(?:feature|endpoint|route|service|component|command|support|handler|page)|create\s+(?:a\s+|an\s+)?(?:feature|endpoint|service|component|module)|build\s+(?:a\s+|an\s+)?(?:feature|endpoint|service|ui|page))\b"
            r"|triển\s+khai\s+(?:tính\s+năng|chức\s+năng|endpoint|api)|bổ\s+sung\s+chức\s+năng|thêm\s+chức\s+năng|tạo\s+tính\s+năng|viết\s+endpoint)"
        ),
        "feature implementation intent detected",
    ),
    (
        "debugging",
        re.compile(
            r"(?i)(?:\b(?:debug|investigate\s+(?:the\s+)?(?:bug|crash|error|failure)|root\s+cause|failing\s+(?:build|test|request)|stack\s+trace|exception|crash(?:es|ing)?)\b"
            r"|sửa\s+lỗi|khắc\s+phục\s+lỗi|không\s+chạy|không\s+gọi\s+được|bị\s+lỗi)"
        ),
        "debugging/bugfix intent detected",
    ),
    (
        "small_fix",
        re.compile(
            r"(?i)(?:\b(?:typo|rename\s+(?:a\s+)?variable|small\s+fix|quick\s+fix|minor\s+fix|fix\s+(?:a\s+)?typo)\b"
            r"|sửa\s+chính\s+tả|sửa\s+nhỏ)"
        ),
        "small/localized fix intent detected",
    ),
    (
        "testing",
        re.compile(
            r"(?i)(?:\b(?:unit\s+tests?|integration\s+tests?|e2e\s+tests?|add\s+tests?|write\s+tests?|run\s+tests?|test\s+suite|pytest|jest|vitest|junit|unittest)\b"
            r"|kiểm\s+thử|viết\s+test|chạy\s+test)"
        ),
        "testing objective detected",
    ),
    (
        "documentation",
        re.compile(
            r"(?i)(?:\b(?:readme|changelog|documentation|update\s+docs|write\s+docs|api\s+docs)\b"
            r"|tài\s+liệu|cập\s+nhật\s+readme)"
        ),
        "documentation objective detected",
    ),
    (
        "explanation",
        re.compile(
            r"(?i)(?:\b(?:explain|what\s+does|how\s+does|walk\s+me\s+through|why\s+does|summarize\s+how)\b"
            r"|giải\s+thích|tại\s+sao|hoạt\s+động\s+như\s+thế\s+nào)"
        ),
        "explanation intent detected",
    ),
    (
        "question",
        re.compile(r"(?i)(?:\b(?:what\s+is|how\s+to|can\s+i|where\s+is)\b|là\s+gì|ở\s+đâu|\?\s*$)"),
        "question intent detected",
    ),
]

CRITICAL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("database_migration", re.compile(r"(?i)(?:\b(?:db\s+migration|database\s+migration|schema\s+migration|migrate\s+(?:database|schema|data)|alembic|flyway|liquibase)\b|di\s+chuyển\s+cơ\s+sở\s+dữ\s+liệu)")),
    ("authentication_authorization", re.compile(r"(?i)(?:\b(?:auth(?:entication|orization)?|oauth2?|jwt|session\s+token|rbac|sso|login|password\s+reset)\b|đăng\s+nhập|xác\s+thực|phân\s+quyền)")),
    ("payment_billing", re.compile(r"(?i)(?:\b(?:payment|billing|checkout|stripe|invoice|refund|payout|transaction\s+ledger)\b|thanh\s+toán|hóa\s+đơn)")),
    ("destructive_data_op", re.compile(r"(?i)(?:\b(?:drop\s+table|delete\s+database|truncate\s+table|wipe\s+data|purge\s+production)\b|xóa\s+database|xóa\s+bảng)")),
    ("production_change", re.compile(r"(?i)(?:\b(?:production\s+(?:deploy|db|database|server|config|release)|prod\s+deploy)\b|môi\s+trường\s+production)")),
    ("security_sensitive", re.compile(r"(?i)(?:\b(?:encryption|cryptography|secret\s+key|private\s+key|security\s+policy|csrf|xss|sql\s+injection)\b|bảo\s+mật|mã\s+hóa)")),
    ("major_architecture", re.compile(r"(?i)(?:\b(?:major\s+architecture|rewrite\s+(?:the\s+)?(?:core|system))\b|kiến\s+trúc\s+lớn)")),
]

FRONTEND_RE = re.compile(
    r"(?i)(?:\b(?:frontend|front[\s-]end|react|vue|next\.?js|svelte|angular|css|tailwind|html|ui\s+component|component|page\s+layout)\b|giao\s+diện)"
)
BACKEND_RE = re.compile(
    r"(?i)(?:\b(?:backend|back[\s-]end|api|endpoint|rest|graphql|fastapi|django|flask|spring\s+boot|express|nestjs|database|sql|postgres|redis|service)\b|máy\s+chủ|cơ\s+sở\s+dữ\s+liệu)"
)
MULTI_STEP_RE = re.compile(
    r"(?i)(?:\b(?:and\s+also|multi[\s-]step|end[\s-]to[\s-]end|across\s+multiple|both\s+backend\s+and\s+frontend)\b|đồng\s+thời|cả\s+backend\s+và\s+frontend)"
)

PRIMARY_PRIORITY = (
    "project_continuation",
    "architecture_design",
    "feature_implementation",
    "refactoring",
    "debugging",
    "devops",
    "ml_data",
    "code_review",
    "testing",
    "small_fix",
    "documentation",
    "explanation",
    "question",
)

ROLE_BY_TYPE: dict[str, str] = {
    "question": "leader",
    "explanation": "leader",
    "small_fix": "leader",
    "documentation": "leader",
    "project_continuation": "leader",
    "architecture_design": "architect",
    "code_review": "code-reviewer",
    "testing": "tester",
    "devops": "devops-engineer",
    "ml_data": "ml-engineer",
}


def _fail(code: str, message: str, exit_code: int = 2) -> int:
    payload = {"ok": False, "schema_version": SCHEMA_VERSION, "error_code": code, "error": message}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    sys.stderr.write(f"classify_task error [{code}]: {message}\n")
    return exit_code


def _read_json_stdin() -> tuple[dict[str, Any] | None, str | None, str | None]:
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        return None, "input_too_large", f"Input exceeds maximum allowed {MAX_INPUT_BYTES} bytes."
    if not raw.strip():
        return None, "empty_input", "Expected JSON object on stdin."
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, "invalid_json", f"Malformed JSON input: {exc}"
    if not isinstance(data, dict):
        return None, "invalid_schema", "Top-level JSON value must be an object."
    return data, None, None


def classify(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    reasons: list[str] = []
    matched_types: list[str] = []

    for ttype, pattern, reason in OBJECTIVE_PATTERNS:
        if pattern.search(cleaned):
            matched_types.append(ttype)
            reasons.append(reason)

    # Disambiguate: explicit small_fix vs debugging
    if "small_fix" in matched_types and "debugging" in matched_types and len(cleaned) <= 80:
        matched_types = [t for t in matched_types if t != "debugging"]

    # Disambiguate: explanation/question should not be overridden by incidental keywords
    # when the user is clearly asking "explain ..." or "what is ...?" without action verbs.
    action_types = {
        "feature_implementation",
        "refactoring",
        "debugging",
        "small_fix",
        "devops",
        "ml_data",
        "code_review",
        "testing",
        "architecture_design",
        "project_continuation",
    }
    if ("explanation" in matched_types or "question" in matched_types) and not (set(matched_types) & action_types):
        primary_type = "explanation" if "explanation" in matched_types else "question"
    elif matched_types:
        ordered = [t for t in PRIMARY_PRIORITY if t in matched_types]
        primary_type = ordered[0]
    else:
        primary_type = "feature_implementation" if len(cleaned) > 40 else "question"
        reasons.append("default fallback classification (host agent should clarify if ambiguous)")

    secondary_objectives = [
        t for t in PRIMARY_PRIORITY
        if t in matched_types and t != primary_type and t not in ("question", "explanation")
    ]
    all_objectives = [primary_type, *secondary_objectives]

    risk_flags = [name for name, pat in CRITICAL_PATTERNS if pat.search(cleaned)]
    has_frontend = bool(FRONTEND_RE.search(cleaned))
    has_backend = bool(BACKEND_RE.search(cleaned))

    if risk_flags:
        complexity = "critical"
        reasons.append(f"critical risk flags: {', '.join(risk_flags)}")
    elif primary_type in ("question", "explanation", "small_fix", "documentation") and not secondary_objectives:
        complexity = "simple"
    elif (
        primary_type in ("architecture_design", "refactoring")
        or (has_backend and has_frontend)
        or len(all_objectives) >= 3
        or bool(MULTI_STEP_RE.search(cleaned))
    ):
        complexity = "complex"
        reasons.append("multi-domain or architectural scope detected")
    else:
        complexity = "medium"

    # Determine recommended role(s) without hardcoding provider/model
    recommended_roles: list[str] = []

    def _add_role(r: str) -> None:
        if r not in recommended_roles:
            recommended_roles.append(r)

    if primary_type in ROLE_BY_TYPE:
        _add_role(ROLE_BY_TYPE[primary_type])
    else:
        if has_backend and has_frontend:
            _add_role("backend-developer")
            _add_role("frontend-developer")
        elif has_frontend:
            _add_role("frontend-developer")
        elif has_backend:
            _add_role("backend-developer")
        else:
            _add_role("leader" if complexity == "simple" else "backend-developer")

    for sec in secondary_objectives:
        if sec in ROLE_BY_TYPE:
            _add_role(ROLE_BY_TYPE[sec])

    if complexity in ("complex", "critical") and "code-reviewer" not in recommended_roles:
        _add_role("code-reviewer")

    primary_role = recommended_roles[0]
    needs_worker = complexity in ("medium", "complex", "critical") and (
        primary_role != "leader" or len(recommended_roles) > 1
    )

    if complexity == "simple":
        suggested_review_level = "self_review"
    elif complexity == "medium":
        suggested_review_level = "standard_review"
    else:
        suggested_review_level = "independent_review_required"

    requires_confirmation = complexity == "critical"

    return {
        "ok": True,
        "schema_version": SCHEMA_VERSION,
        "task_type": primary_type,
        "secondary_objectives": secondary_objectives,
        "objectives": all_objectives,
        "complexity": complexity,
        "recommended_role": primary_role,
        "recommended_roles": recommended_roles,
        "needs_worker": needs_worker,
        "suggested_review_level": suggested_review_level,
        "risk_flags": risk_flags,
        "requires_confirmation": requires_confirmation,
        "reasons": reasons,
        "advisory_note": (
            "Deterministic local recommendation. Host agent may adjust classification "
            "after semantic clarification. Critical risk flags require explicit user "
            "confirmation and never grant permission for high-impact actions."
        ),
    }


def main() -> int:
    data, err_code, err_msg = _read_json_stdin()
    if err_code is not None or data is None:
        return _fail(err_code or "invalid_input", err_msg or "Invalid input.")

    raw_text = data.get("request", data.get("text"))
    if not isinstance(raw_text, str) or not raw_text.strip():
        return _fail("missing_request", "Field 'request' (non-empty string) is required.")
    if len(raw_text) > MAX_TEXT_CHARS:
        return _fail("request_too_long", f"Field 'request' exceeds {MAX_TEXT_CHARS} characters.")

    result = classify(raw_text)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
