# Human Approval

Human approval creates a persistent approval request, pauses the run, and allows approve/reject/edit decisions from the UI. In this MVP, approval resolves the paused action and records an auditable result.

Approval decisions use a conditional database state transition from `pending` to
the selected terminal state. This means concurrent approve/reject submissions
have one winner; a stale second request receives HTTP 409 and cannot overwrite
the first decision. An edited approval input is persisted as part of the same
atomic transition and is rechecked by the policy engine when the run resumes.

## Extension notes

Keep README claims tied to real code. Add tests whenever changing this module.
