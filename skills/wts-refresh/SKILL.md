---
name: wts-refresh
description: Revisit operation cards identified by the deterministic OpenAPI comparison report after a contract change.
---

# Refresh affected cards

Start from a deterministic comparison report for the configured source and current revision. The shared checker is still in development. When a report cannot be produced, report that limitation and stop the refresh. A developer may still request a manual review of a named operation with `wts-describe`.

For each finding in scope:

1. Read the operation key, changed contract element and affected card. Follow any referenced schema identified in the report.
2. For an added operation, use [wts-describe](../wts-describe/SKILL.md). For a changed operation, check which existing explanations or examples depend on the change. Preserve the rest of the card.
3. When an operation was removed, report its exact key and existing card path. A rename appears as a removal and an addition until the developer identifies the replacement.
4. Record any newly discovered mismatch between the handler and the published contract. Keep unresolved findings visible.

Return the revised card paths and the findings that need developer review. Accepting a new baseline is a separate explicit action for the named operation.
