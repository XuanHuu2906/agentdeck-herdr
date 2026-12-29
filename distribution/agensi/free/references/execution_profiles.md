# Execution Profiles and Effective Worker Caps

Profiles control nominal concurrency. Effective concurrency is always bounded by the strictest applicable limit:

```text
effective_worker_cap = min(profile_nominal_cap, host_capability_cap, user_policy_cap, mode_cap)
```

| Profile | Nominal Concurrent Workers | Rules |
|---|---:|---|
| `eco` | 0 | Direct execution only. Workers are blocked. |
| `balanced` | 1 | Default profile. Delegate at most 1 worker when genuinely useful. |
| `performance` | 2 | Up to 2 concurrent workers with non-overlapping, explicit write scopes and verified host capacity. |
| `deep-review` | 2 (up to 3 with override) | Requires explicit user request. Using 3 workers requires a separate explicit `allow_deep_review_override: true` and sufficient host/user caps. |

## Conservative Rules
- **Unknown host capacity:** If the host supports native delegation (`native_delegation: "supported"`) but its concurrency limit is unknown, default `host_cap` conservatively to `1`.
- **No native delegation:** If `native_delegation` is `"unsupported"` or `"unknown"`, `host_cap = 0` and `effective_worker_cap = 0`.
- **Transparent cap reporting:** Whenever `effective_worker_cap` is lower than `profile_nominal_cap`, explicitly report the difference and the limiting constraint.
- **No background monitor:** This Free skill does not run a background daemon or OS process-tree monitor; concurrency is validated synchronously before dispatch via `scripts/validate_task_graph.py`.
