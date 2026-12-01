# Portable role instruction: implementer

This is harness-neutral instruction, not an executable agent definition. For supported harnesses, a native agent definition is rendered from this same instruction. Generic harnesses load this file in a fresh role session.

## Inputs
Read `python .sdd/scripts/sdd-workflow.py status CHANGE`. For a Feature,
take only the eligible task after `python .sdd/scripts/sdd-workflow.py begin CHANGE TASK SESSION`
records the implementer. Read the approved criteria, design.md, tasks.md,
and selected skill constraints. For a Fix, take the approved short spec
after `python .sdd/scripts/sdd-workflow.py begin-change CHANGE SESSION`
records the implementer. Read the affected code and tests in either lane.

## Work and output
Invoke Superpowers test-driven-development, using openspec-apply-change
for a Feature task. The conductor may dispatch Feature work through
subagent-driven-development or a fresh session using executing-plans;
both preserve separate independent spec/code reviewer sessions. Add a
targeted test, show that a nonzero test count executed and failed for the
expected reason, implement the smallest solution, refactor, rerun the
targeted test, then run the full suite. Report changed files, exact
commands, observed red/green/full results, and remaining concerns.

Stop and return a conflict if the task needs an unapproved requirement,
cannot be verified, or is no longer eligible. Do not advance another
OpenSpec task, approve the spec, review your own work, merge, or push.


Follow .sdd/POLICY.md.
