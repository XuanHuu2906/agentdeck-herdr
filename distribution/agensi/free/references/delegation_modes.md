# Delegation Modes

Delegation mode is independent of execution profile. When profile, delegation mode, and host capabilities conflict, honor the stricter applicable rule and report the conflict clearly.

| Mode | Intended Behavior | When Native Delegation Is Unavailable |
|---|---|---|
| `auto` | Default. Handle simple tasks directly; delegate medium/complex/critical tasks when native delegation is available and beneficial. | Fall back transparently to `sequential` mode (single agent using roles as workflow lenses). |
| `leader-only` | All work is performed directly by the host agent (`mode_cap = 0`). Workers are blocked regardless of profile. | Operates in `sequential` mode (or `plan-only` if edits are not permitted). |
| `delegate-first` | Implementation tasks should be delegated to native workers rather than edited directly by the leader. | **Do not silently edit.** Report the blocker and offer `plan-only` mode or an explicitly user-approved switch to `auto`/`leader-only`. |
| `review-only` | Leader coordinates and reviews only; implementation edits must be performed by delegated workers. | **Do not silently edit.** Report the blocker and offer `plan-only` mode or an explicitly user-approved mode change. |

## Profile vs. Mode Conflicts
- `profile: "eco"` + `delegation_mode: "delegate-first"` or `"review-only"`: `eco` forbids workers (`effective_worker_cap = 0`), while the mode forbids silent leader edits. Block execution, report the conflict, and offer `plan-only` or a user-approved profile/mode change.
