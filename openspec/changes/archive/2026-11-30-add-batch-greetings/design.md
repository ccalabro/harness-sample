# Batch Greetings Implementation Plan

> For agentic workers: use superpowers:subagent-driven-development and openspec-apply-change for the eligible task. The repository's independent review gates apply.

**Goal:** Deliver the approved batch API and explain the development lanes in README.
**Architecture:** Reuse `greet_person` for every list entry and build a fresh result list. Keep the pure Python module and existing pytest layout.
**Tech Stack:** Python, pytest, uv, OpenSpec.
**Spec:** `specs/personalized-greetings/spec.md` and `proposal.md` in this change.

## Context

Inspected `greeting.py`, `tests/test_greeting.py`, README, `.sdd/POLICY.md`, `.sdd/config.yaml`, and the approved proposal/spec. The application has four pytest cases, no project package configuration or CI suite, and no configured workflow checks. README documents `uv run --with pytest python -m pytest -q`. Existing workflow edits belong to the user and must be preserved.

## Global Constraints

- Add `greet_people(names: list[str]) -> list[str]` without changing individual greetings or adding dependencies.
- Do not mutate input; preserve order, duplicates, capitalization, and internal whitespace.
- Reject any blank name with the existing exact ValueError message; return no partial result.
- Document all three existing lanes and when each applies. No workflow behavior changes.
- Do not commit, stage, push, or name the excluded source project in new content.

## Decisions

Use a list comprehension calling `greet_person`, rather than duplicating normalization or incrementally exposing results. Eager evaluation naturally raises before a result can be returned. No special handling for non-list or non-string inputs: they are outside the approved contract.

Keep feature, regression tests, usage example, and lane documentation together in T001: this is one small deliverable. README should update the introductory workflow bullets and setup section as well as add lane explanations, so existing blanket claims do not contradict the new section. Feature needs OpenSpec and Superpowers; Fix needs Superpowers but no OpenSpec; Small Change uses standalone workflow. Explain spec approval for Feature/Fix, independent verification in all lanes, Small Change escalation, and separate publication authorization. Preserve historical demo/commit descriptions as history.

## Review Focus

Empty output must be a fresh list; valid and invalid input lists must remain unchanged; repeated normalized names must retain duplicates; single-person internal spaces must remain supported. T001 tests pin each behavior. No additional uncovered failure classes within the specified input contract were found.

## Spec-derived skill checklist and analysis

The conductor read and executed the selected skills during planning; analysis outputs follow. Commands below are planned checks, not claims of execution.

| Skill | Applicability and criterion | Output and resulting work |
| --- | --- | --- |
| sdd-test-strategy | Applies to every Feature; all approved scenarios | Test mapping below; T001 red/green and full suite |
| sdd-api-contract-review | Applies: new public Python function | Contract analysis below; T001 compatibility and error tests |
| sdd-threat-model | Applies: caller-supplied names | Threat analysis below; T001 negative and integrity tests |
| sdd-database-migration-review | Not applicable: no persistent state or schema | No migration tasks |
| sdd-accessibility-review | Not applicable: no UI or interaction changes; README is repository prose | No UI tests |
| sdd-observability-review | Not applicable: pure synchronous function, no runtime service, job, telemetry, or operational changes | No telemetry tasks |

### Test strategy output

All API checks use deterministic list/string fixtures with no network or external services. They are unit tests that also exercise the public Python contract. No end-to-end or integration boundary is introduced.

| Criterion | Test/scenario and failure caught | Task | Command |
| --- | --- | --- | --- |
| Ordered output | Two distinct names return exact ordered strings; catches reversal/dropped entries | T001 | Targeted batch command below |
| Normalize, duplicate, preserve internal spaces | Approved three-name example; catches over-normalization and deduplication | T001 | Targeted batch command |
| Fresh empty result | `result == []` and `result is not names`; catches aliasing | T001 | Targeted batch command |
| No input mutation | Assert originals after success and failure; catches in-place normalization | T001 | Targeted batch command |
| Blank rejection/no partial result | Parameterize empty/whitespace values in first, middle, last positions; exact ValueError; catches silent skipping or partial returns | T001 | Targeted batch command |
| Individual greeting compatibility | Existing tests plus internal-space assertion; catches regression | T001 | Full suite below |
| README lanes and usage | Manually compare README against sdd-run and POLICY: each lane has purpose, steps, approval, selection example; setup and overview agree. Execute displayed API example and assert its expected result. | T001 | Full suite and example execution |

Targeted: `uv run --with pytest python -m pytest tests/test_greeting.py -k greet_people -q`.
Full suite: `uv run --with pytest python -m pytest -q`.
Document positive test counts and expected red failure before implementing. Inspect `git diff --check` and run `openspec validate add-batch-greetings --strict` before review.

### API contract review output

Producer: `greeting.py`; consumers: Python callers and the README example. New machine-readable contract is the annotated `list[str] -> list[str]` signature plus executable pytest assertions. No wire schema is needed for an in-process API. `greet_person` retains its signature, output, and error. The new function has no optional parameters or defaults; empty input is valid; ordering and duplicates are significant; invalid blank values raise rather than return error values. No auth, retries, pagination, serialization, or deprecation applies to this pure local call. No breaking version change is required. T001 tests both old and new consumer contracts.

### Threat model output

Assets are caller input integrity and result correctness; actor is the in-process caller; entry point is the new function. Flow: supplied strings -> existing string trimming -> formatted return strings. No new privilege boundary, network, filesystem, process execution, persistence, logging, or dependency is introduced.

- Input corruption: in-place edits could damage caller state. Mitigation: fresh output only; T001 success/failure immutability tests. Residual risk: concurrent caller mutation is outside this API contract.
- Blank input could yield misleading greetings. Mitigation: reuse existing validation; T001 exact-error tests at multiple positions.
- Injection/secret exposure: strings are returned as data, never executed or logged; no new interpreter/sink. No scanner is configured or justified for this tiny pure function. HTML escaping belongs to a future rendering consumer.
- Resource exhaustion: eager output uses memory proportional to input size, as required by list output. No unapproved size limit is introduced; callers control batch size. Auth/payment/path traversal categories have no corresponding surface here.

## Risks / Trade-offs

Eager evaluation allocates one output string per name; this matches the approved list contract. README may drift from workflow policy; direct manual comparison is required in T001. User workflow edits remain part of the whole working tree and must be visible to reviewers without being rewritten by this task.

## Migration Plan

No data migration or rollout flag is needed. Rollback removes the new API, its tests, and its documentation. Publication remains separately authorized. No unresolved questions.
