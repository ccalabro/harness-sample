<!-- sdd-managed:start -->
# Mandatory SDD routing

When the user asks to add, implement, change, fix, refactor, or otherwise do
repository work, including small docs edits, invoke this repository's `sdd-run` skill immediately, before
exploring, planning, or editing. Do not implement directly outside that skill.
Use the harness's native skill invocation mechanism; if it cannot invoke a
project skill, read `.agents/skills/sdd-run/SKILL.md` and follow it exactly.

The conductor routes to Feature, Fix (including hotfixes), or Small Change.
Feature uses OpenSpec and optional brainstorming. Fix uses a short specification
and regression verification. Small Change uses the request as scope and pauses
for a user decision if a behavior change is needed. All lanes require actual
verification and independent review. Run `python .sdd/scripts/sdd-workflow.py status CHANGE`
before each phase. Only a human can approve a Feature or Fix specification.
Model and harness guidance is under `.sdd/harnesses/`.
<!-- sdd-managed:end -->
