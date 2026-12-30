# Copilot Instructions: Northstar Motor Local Insurance Portal

## Project context

- This project is a local, single-user insurance portal demonstration.
- Main areas are `www/`, `Agents/Evidence_Requirements/`, `data/`, and `Docs/`.
- The evidence and requirements implementation is rule-based and deterministic; it is not an autonomous approval system.
- Preserve the local-only design unless the user explicitly requests deployment or external integration.

## Persistent goals

Prioritize these goals:

1. Project must finish by January 11, 2027 with a working solution and all six agents working.
2. All six agent must follow the roles list in "Docs/Agents - Roles.xlsx" file.
3. Improve the Northstar Motor portal and Evidence & Requirements Agent without expanding scope unexpectedly.
4. Improve evidence accuracy, explainability, confidence, extraction provenance, and manual-review workflows.
5. Keep supporting-document add, replacement, deletion, and layout behavior reliable and user-friendly.
6. Preserve existing portal behavior and local storage conventions.
7. Keep validation deterministic and auditable; do not allow an LLM or AI component to directly grant binding insurance approval.
8. Surface limitations and verification clearly.

## Before making changes

- Restate or internally confirm the active goal and acceptance criteria.
- Read the relevant implementation files before editing.
- Identify related UI, API, persistence, and agent surfaces.
- Keep changes surgical and consistent with existing patterns.
- Do not make unrelated architecture, security, UI, or deployment changes.
- Ask a clarification question if requirements or scope are materially ambiguous.

## Scope discipline

- Use the current request as the primary scope.
- Persistent goals are priorities, not permission to add unrequested features.
- Do not silently turn a focused request into broader refactoring or modernization.
- If a requested change conflicts with local-only behavior, deterministic validation, or existing scope, call it out and ask before proceeding.

## Evidence & Requirements Agent

- Keep workflow requirements explicit and maintainable.
- Preserve support for New Business, MTA, Claims, and Renewal.
- Prefer document classification, structured extraction, confidence/provenance, and deterministic validation.
- OCR failures, unsupported files, missing evidence, missing information, and conflicts should be distinguishable.
- Report application/document conflicts with source values and an explanation.
- Avoid false readiness; uncertain or low-confidence evidence should go to manual review.
- Any future LLM-assisted extraction or classification must have constrained output, deterministic final validation, and no direct approval authority.

## Portal and document behavior

- Supporting documents must be appendable; uploaded attachments should not replace unrelated documents.
- Duplicate names require an explicit user replace confirmation.
- If replacement is cancelled, do not add or overwrite the duplicate.
- Document deletion must have clear confirmation or an explicit user control.
- Preserve 8 MB per-file and 20 MB total limits unless the request explicitly changes them.
- Keep policy edit/view layout consistent and align controls with the form's value column.
- Continue storing submissions as JSONL and rebuilding the workbook using existing project conventions.

## Implementation preferences

- Follow existing Python standard-library server patterns and existing HTML/JavaScript patterns.
- Prefer small, complete changes and existing helpers.
- Preserve backward compatibility when practical.
- Do not introduce external services or dependencies unless explicitly requested or necessary and justified.
- Add or update focused tests when behavior is introduced or corrected.
- Run the smallest relevant syntax/build/test command; explain what was not tested.

## Verification

For every change, report:

- Active goal/status.
- Files changed.
- User-visible behavior.
- Verification performed.
- Remaining risks or items not tested.

When user-provided instructions conflict with this file, follow the more specific and current user request unless it would violate the project’s safety or scope constraints.
