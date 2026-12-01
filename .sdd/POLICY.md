# Repository SDD policy

The conductor selects a lane for each change. Feature uses OpenSpec and
independent plan, task, security, and final reviews. Fix uses a short local
specification and one independent final review. A human approves Feature and
Fix specifications before implementation. Small Change uses the request as
scope and requires independent final review. Use the generated project scripts
to determine the next eligible step.

Use TDD for Feature implementation and Fix regression tests. Confirm tests
actually ran, and run the application suite before independent review in every
lane. If a Small Change needs a behavior change, explain it and wait for the
user's scope decision before proceeding.
Define machine-readable contracts when a change crosses a system boundary.
Cover authentication, authorization, sensitive data, and dependency risks in
specifications and security reviews as relevant to the change.

Reviews cite evidence and distinguish blockers from advisories. Failed required
checks and exhausted repair budgets block the change. Agents cannot invent or
assume specification approval or grant themselves new execution permissions.
After the conductor has presented the specification and explicitly asked, a
human may reply `approved` in that active harness conversation; the conductor
may then record that attestation. The sole routine human review is specification
approval; uncertainty may still require a question.

Do not merge, push, or deploy without a separate user request. Never place keys
in repository configuration. This policy is generic; adapt it for this project
or reference an existing constitution here.
