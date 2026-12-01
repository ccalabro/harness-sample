"""Evidence-based lifecycle. Review submissions are attestations, not a security boundary."""

from __future__ import annotations

import json
import re
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from sdd_workflow_runtime import (SDDError, atomic_write, change_path, digest, load, now, read_json, require_success, run, safe_path, write_json)
from sdd_workflow_runtime import repo_lock as portable_lock

TASK = re.compile(r"^\s*- \[([ xX])\]\s+(T[\w-]+)\s+(.+)$", re.MULTILINE)
REVIEW_KINDS = {"plan", "spec", "code", "security", "final"}
LANES = {"feature", "fix", "small-change"}


@dataclass(frozen=True)
class ReviewResult:
    verdict: str
    blockers: list[str]
    advisories: list[str]
    evidence: list[str]
    reviewer: str
    model: str
    revision: str

    @classmethod
    def parse(cls, data: dict[str, Any]) -> ReviewResult:
        try:
            result = cls(**data)
        except TypeError as exc:
            raise SDDError(
                "Review needs verdict, blockers, advisories, evidence, reviewer, model, revision"
            ) from exc
        if result.verdict not in ("PASS", "FAIL") or bool(result.blockers) != (
            result.verdict == "FAIL"
        ):
            raise SDDError("PASS must have no blockers; FAIL must have blockers")
        for value in (result.blockers, result.advisories, result.evidence):
            if not isinstance(value, list) or not all(
                isinstance(v, str) and v.strip() for v in value
            ):
                raise SDDError("Review findings and evidence must be lists of non-empty strings")
        if not result.evidence or not all(
            isinstance(v, str) and v.strip()
            for v in (result.reviewer, result.model, result.revision)
        ):
            raise SDDError(
                "Review must identify an independent reviewer session, actual model, and evidence"
            )
        return result


@dataclass(frozen=True)
class WorkflowState:
    change: str
    phase: str
    task: str | None
    reason: str
    revision: str
    spec_revision: str
    plan_revision: str
    required_reviews: list[str]
    brainstorming: str | None = None
    lane: str = "feature"
    scope: str | None = None
    changed_files: list[str] | None = None
    scope_revision: str | None = None


def workflow_lock(root: Path) -> AbstractContextManager[None]:
    # The installed CLI and standalone scripts write the same run records.
    return portable_lock(root, error=SDDError)


def brainstorming_choice(root: Path, change: str) -> str | None:
    """Read a local workflow preference, outside all approval/review revisions."""
    data = read_json(_preferences_path(root, change), {})
    if not isinstance(data, dict) or data.get("brainstorming") not in (None, "yes", "no"):
        raise SDDError("Brainstorming preference must be yes or no")
    choice: str | None = data.get("brainstorming")
    return choice


def set_brainstorming(root: Path, change: str, choice: str) -> None:
    """Record an explicit per-change answer without granting workflow approval."""
    if choice not in ("yes", "no"):
        raise SDDError("Brainstorming choice must be yes or no")
    change_path(root, change)
    with workflow_lock(root):
        if _lane_record(root, change).get("lane", "feature") != "feature":
            raise SDDError("Brainstorming preferences apply to the Feature lane")
        write_json(_preferences_path(root, change), {"brainstorming": choice})


def _preferences_path(root: Path, change: str) -> Path:
    change_path(root, change)
    return safe_path(root, f".sdd/runs/{change}-preferences.json")


def _lane_path(root: Path, change: str) -> Path:
    change_path(root, change)
    return safe_path(root, f".sdd/runs/changes/{change}.json")


def _lane_record(root: Path, change: str) -> dict[str, Any]:
    data = read_json(_lane_path(root, change), {})
    if not isinstance(data, dict) or (data and (
        data.get("schema_version") != 1 or not isinstance(data.get("lane"), str)
        or data["lane"] not in LANES
    )):
        raise SDDError("Invalid change lane record")
    return data


def start_lane(root: Path, change: str, lane: str, scope: str) -> None:
    if lane not in LANES or not scope.strip():
        raise SDDError("Start requires feature, fix, or small-change and the change scope")
    scope = scope.strip()
    with workflow_lock(root):
        current = _lane_record(root, change)
        if current:
            if current["lane"] == lane and current["scope"] == scope:
                return
            raise SDDError("This change already has a lane and scope; resume the existing change")
        if change_path(root, change).exists() or _preferences_path(root, change).exists():
            raise SDDError("This change already uses the Feature lane; resume it")
        data = _empty_records()
        data.update(lane=lane, scope=scope)
        if lane != "feature":
            data.update(run_id=uuid4().hex, baseline=code_files(root, include_workflow=True),
                        implementers=[])
        data["events"].append({"at": now(), "event": f"lane-started:{lane}"})
        write_json(_lane_path(root, change), data)


def set_fix_spec(root: Path, change: str, spec: str) -> None:
    if not spec.strip():
        raise SDDError("A short fix specification is required")
    with workflow_lock(root):
        data = _lane_record(root, change)
        if data.get("lane") != "fix":
            raise SDDError("A short fix specification applies to the Fix lane")
        if data.get("fix_spec") != spec.strip():
            data["fix_spec"] = spec.strip()
            data.pop("approval", None)
            persist(root, change, data, "fix-specification-updated")


def begin_change(root: Path, change: str, implementer: str) -> None:
    implementer = implementer.strip()
    if not implementer:
        raise SDDError("Provide the implementer session ID")
    with workflow_lock(root):
        current = status(root, change)
        if current.lane == "feature" or current.phase not in (
            "implementation", "verification", "final-review",
        ):
            raise SDDError(f"Cannot begin a Fix or Small Change in {current.phase}")
        data = records(root, change)
        if implementer not in data["implementers"]:
            data["implementers"].append(implementer)
            persist(root, change, data, "implementer-registered")


def pause_scope(root: Path, change: str, reason: str) -> None:
    if not reason.strip():
        raise SDDError("Explain the behavior change that needs a user decision")
    with workflow_lock(root):
        current = status(root, change)
        if current.lane != "small-change" or current.phase not in (
            "implementation", "verification", "final-review",
        ):
            raise SDDError(f"Cannot pause Small Change for a scope decision in {current.phase}")
        data = records(root, change)
        data["scope_question"] = reason.strip()
        data["scope_revision"] = uuid4().hex
        persist(root, change, data, "scope-decision-requested")


def resolve_scope(root: Path, change: str, decision: str, expected: str | None) -> None:
    if decision not in ("continue", "fix", "feature", "stop"):
        raise SDDError("Scope decision must be continue, fix, feature, or stop")
    with workflow_lock(root):
        data = _lane_record(root, change)
        if data.get("lane") != "small-change" or not data.get("scope_question"):
            raise SDDError("There is no pending Small Change scope decision")
        if not expected or data.get("scope_revision") != expected:
            raise SDDError("The pending scope decision has changed; present it to the user again")
        question = data.pop("scope_question")
        data.pop("scope_revision")
        data.setdefault("scope_decisions", []).append({"reason": question, "decision": decision})
        data.pop("checks", None)
        if decision == "stop":
            data["stopped"] = True
        elif decision in ("fix", "feature"):
            data["lane"] = decision
        data["events"].append({"at": now(), "event": f"human-scope-decision:{decision}"})
        write_json(_lane_path(root, change), data)


def artifacts(root: Path, change: str) -> tuple[str, str]:
    folder = change_path(root, change)
    spec_paths = [folder / "proposal.md", *sorted((folder / "specs").rglob("*.md"))]
    spec = {
        str(p.relative_to(folder)): p.read_text(encoding="utf-8") for p in spec_paths if p.is_file()
    }
    plan: dict[str, str] = {"spec_revision": digest(str(spec))}
    for name in ("design.md", "tasks.md"):
        path = folder / name
        if path.exists():
            plan[name] = re.sub(r"\[[xX]\]", "[ ]", path.read_text(encoding="utf-8"))
    return digest(str(spec)), digest(str(plan))


def _git_entries(root: Path, args: list[str]) -> list[str]:
    result = run(["git", *args], root)
    require_success(result)
    return result.stdout.split("\0")


def code_files(root: Path, *, include_workflow: bool = False) -> dict[str, str]:
    """Tracked and non-ignored untracked content, including deletion markers.

    A symlink is hashed from the bytes it points at when that target stays
    inside the repository and is not ignored. Links outside the repository,
    links to ignored paths, and checked-out submodules are rejected so a
    review cannot stay valid after those bytes change.
    """
    names = _git_entries(root, ["ls-files", "--cached", "--others", "--exclude-standard", "-z"])
    files: dict[str, str] = {}
    root_resolved = root.resolve()
    for name in sorted(set(names)):
        if not name or name.startswith(".sdd/runs/"):
            continue
        if not include_workflow and name.startswith((".sdd/", "openspec/")):
            continue
        path = root / name
        if path.is_symlink():
            files[name] = _hash_review_symlink(root_resolved, path, name)
            if include_workflow:
                files[name] = digest(f"link:{path.readlink()}:{files[name]}")
        elif path.is_dir() and (path / ".git").exists():
            raise SDDError(f"Review refuses a checked-out submodule: {name}")
        elif path.is_file():
            files[name] = digest(path.read_bytes())
            if include_workflow:
                files[name] = digest(f"file:{path.stat().st_mode & 0o111}:{files[name]}")
        elif not path.exists():
            files[name] = "deleted"
    return files


def _hash_review_symlink(root: Path, path: Path, name: str) -> str:
    target = path.resolve()
    try:
        relative = target.relative_to(root)
    except ValueError as exc:
        raise SDDError(f"Review refuses a symlink outside the repository: {name}") from exc
    ignored = run(["git", "check-ignore", "-q", "--", relative.as_posix()], root)
    if ignored.code == 0:
        raise SDDError(f"Review refuses a symlink to an ignored path: {name}")
    if not target.is_file():
        raise SDDError(f"Review refuses a symlink that does not point at a file: {name}")
    return digest(target.read_bytes())


def revision(root: Path, change: str) -> str:
    data = _lane_record(root, change)
    if data.get("lane", "feature") != "feature":
        inputs = _lane_inputs(root, data, code_files(root, include_workflow=True))
        checks = _current_lane_checks(root, change, inputs, data)
        return str(checks["revision"]) if checks else inputs
    return digest(
        json.dumps(
            {
                "artifacts": artifacts(root, change),
                "files": code_files(root),
                "checks": load(root)["checks"],
            },
            sort_keys=True,
        )
    )


def record_path(root: Path, change: str) -> Path:
    if _lane_record(root, change).get("lane", "feature") != "feature":
        return _lane_path(root, change)
    return change_path(root, change) / ".sdd-review.json"


def records(root: Path, change: str) -> dict[str, Any]:
    data = read_json(record_path(root, change), _empty_records())
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise SDDError("Unsupported workflow record version")
    return data


def _empty_records() -> dict[str, Any]:
    return {"schema_version": 1, "reviews": {}, "tasks": {}, "rounds": {}, "events": []}


def tasks(root: Path, change: str) -> list[tuple[str, bool, str]]:
    file = change_path(root, change) / "tasks.md"
    if not file.exists():
        return []
    text = file.read_text(encoding="utf-8")
    result = [(m[1], m[0].lower() == "x", m[2]) for m in TASK.findall(text)]
    checkboxes = re.findall(r"^\s*- \[[ xX]\]", text, re.MULTILINE)
    if len(checkboxes) != len(result) or len({t[0] for t in result}) != len(result):
        raise SDDError("Every task needs a unique ID: - [ ] T001 Description")
    return result


def passed(data: dict[str, Any], key: str, expected: str) -> bool:
    record = data["reviews"].get(key, {})
    return bool(record.get("verdict") == "PASS" and record.get("revision") == expected)


def status(root: Path, change: str) -> WorkflowState:
    folder = change_path(root, change)
    data = records(root, change)
    if data.get("lane", "feature") != "feature":
        return _lane_status(root, change, data)
    spec, plan = artifacts(root, change)
    rev = revision(root, change)
    brainstorming = brainstorming_choice(root, change)
    scope = _lane_record(root, change).get("scope")

    def state(
        phase: str, reason: str, task: str | None = None, reviews: list[str] | None = None
    ) -> WorkflowState:
        return WorkflowState(
            change, phase, task, reason, rev, spec, plan, reviews or [], brainstorming, scope=scope
        )

    if not (folder / "proposal.md").is_file() or not list((folder / "specs").rglob("*.md")):
        return state(
            "specification",
            "Resolve the brainstorming preference, then produce proposal and delta specs "
            "through OpenSpec.",
        )
    if data.get("approval", {}).get("revision") != spec:
        return state(
            "human-spec-review", "Human approval of this specification revision is required."
        )
    if not (folder / "design.md").is_file() or not tasks(root, change):
        return state("planning", "Create design.md and tasks.md using approved requirements.")
    if not passed(data, "plan", plan):
        if len(data["rounds"].get("plan", [])) > load(root)["workflow"]["max_repairs"]:
            return state("blocked", "Plan repair budget exhausted.")
        return state(
            "plan-review",
            "Independent plan reviewer must pass this plan revision.",
            reviews=["plan"],
        )
    files = code_files(root)
    ordered_tasks = tasks(root, change)
    # An active writer may legitimately modify files from earlier tasks. Finish
    # its review round before revisiting the now-stale earlier task evidence.
    ordered_tasks.sort(key=lambda item: not data["tasks"].get(item[0], {}).get("active", False))
    for task_id, checked, _ in ordered_tasks:
        task = data["tasks"].get(task_id, {})
        signatures = task.get("files", {})
        accepted = (
            task.get("accepted")
            and task.get("plan") == plan
            and all(files.get(p, "deleted") == signature for p, signature in signatures.items())
        )
        if checked and accepted:
            continue
        if accepted:
            return state(
                "task-completion",
                "Accepted task needs its checkbox finalized after interruption.",
                task_id,
            )
        if len(data["rounds"].get(task_id, [])) > load(root)["workflow"]["max_repairs"]:
            return state("blocked", f"Repair budget exhausted for {task_id}.", task_id)
        if task.get("active") and task.get("plan") == plan:
            needed = [k for k in ("spec", "code") if not passed(data, f"{task_id}:{k}", rev)]
            if needed:
                return state(
                    "implementation",
                    "Implement/fix this task, then obtain independent reviews.",
                    task_id,
                    needed,
                )
            return state(
                "task-completion",
                "Reviews pass; complete task evidence, then check its box.",
                task_id,
            )
        return state(
            "implementation",
            "Begin this task before implementation; checkboxes are not review evidence.",
            task_id,
            ["spec", "code"],
        )
    checks = data.get("checks", {})
    if checks.get("revision") != rev or not checks.get("passed"):
        return state("verification", "Run required checks and OpenSpec validation.")
    for kind in ("security", "final"):
        if not passed(data, kind, rev):
            if len(data["rounds"].get(kind, [])) > load(root)["workflow"]["max_repairs"]:
                return state("blocked", f"{kind} repair budget exhausted.")
            return state(f"{kind}-review", f"Independent {kind} review required.", reviews=[kind])
    return state(
        "ready-to-archive", "All gates pass; use OpenSpec sync/archive. No automatic merge or push."
    )


def _lane_inputs(root: Path, data: dict[str, Any], files: dict[str, str]) -> str:
    return digest(json.dumps({
        "run_id": data["run_id"], "baseline": data["baseline"], "lane": data["lane"],
        "scope": data["scope"], "fix_spec": data.get("fix_spec"),
        "scope_decisions": data.get("scope_decisions", []),
        "scope_revision": data.get("scope_revision"), "stopped": data.get("stopped", False),
        "files": files, "divergent_index": _divergent_index(root), "checks": load(root)["checks"],
    }, sort_keys=True))


def _divergent_index(root: Path) -> str:
    """Fingerprint staged content where it differs from the reviewed worktree."""
    entries = _git_entries(root, [
        "--no-optional-locks", "status", "--porcelain=v1", "-z", "--no-renames",
        "--untracked-files=all",
    ])
    staged = {entry[3:] for entry in entries if entry and entry[0] not in " ?!"}
    unstaged = {entry[3:] for entry in entries if entry and entry[1] not in " !"}
    paths = staged & unstaged
    if not paths:
        return ""
    index = _git_entries(root, ["ls-files", "--stage", "-z"])
    variants = [entry for entry in index if "\t" in entry and entry.split("\t", 1)[1] in paths]
    return digest(json.dumps([sorted(paths), variants]))


def _check_log_path(root: Path, change: str) -> Path:
    return safe_path(root, f".sdd/runs/{change}-checks.json")


def _current_lane_checks(
    root: Path, change: str, inputs: str, data: dict[str, Any],
) -> dict[str, Any]:
    checks = data.get("checks", {})
    if isinstance(checks, dict) and checks.get("inputs") == inputs:
        log = _check_log_path(root, change)
        try:
            if checks.get("output_digest") == digest(log.read_bytes()):
                return checks
        except FileNotFoundError:
            pass
    return {}


def _lane_status(root: Path, change: str, data: dict[str, Any]) -> WorkflowState:
    lane = data["lane"]
    files = code_files(root, include_workflow=True)
    baseline = data["baseline"]
    changed = sorted(p for p in files.keys() | baseline.keys()
                     if files.get(p, "deleted") != baseline.get(p, "deleted"))
    inputs = _lane_inputs(root, data, files)
    checks = _current_lane_checks(root, change, inputs, data)
    rev = str(checks["revision"]) if checks else inputs
    spec = digest(data["fix_spec"]) if lane == "fix" and data.get("fix_spec") else ""

    def state(phase: str, reason: str, reviews: list[str] | None = None) -> WorkflowState:
        return WorkflowState(change, phase, None, reason, rev, spec, "", reviews or [],
                             lane=lane, scope=data["scope"], changed_files=changed,
                             scope_revision=data.get("scope_revision"))

    if data.get("stopped"):
        return state("stopped", "The user stopped the change. Existing edits are preserved.")
    if data.get("scope_question"):
        return state("scope-decision", data["scope_question"])
    if lane == "fix":
        if not spec:
            return state("fix-specification", "Record the bug, expected behavior, and verification.")
        if data.get("approval", {}).get("revision") != spec:
            return state("human-spec-review", "Human approval of this fix specification is required.")
    if not data["implementers"] or not changed:
        return state("implementation", "Register the implementer and make the scoped change.")
    if len(data["rounds"].get("final", [])) > load(root)["workflow"]["max_repairs"]:
        return state("blocked", "Final review repair budget exhausted.")
    if not checks.get("passed"):
        return state("verification", "Run required project checks and the application test suite.")
    if not passed(data, "final", rev):
        return state("final-review", "Independent review of the diff and test evidence is required.",
                     ["final"])
    return state("completed", "Current checks and independent review pass.")


def persist(root: Path, change: str, data: dict[str, Any], event: str) -> None:
    data["events"].append({"at": now(), "event": event})
    write_json(safe_path(root, str(record_path(root, change).relative_to(root))), data)


def approve(root: Path, change: str, reviewer: str, expected: str) -> None:
    with workflow_lock(root):
        current = status(root, change)
        if current.lane == "small-change":
            raise SDDError("Small Change does not use specification approval")
        if not current.spec_revision or current.phase == "specification" or expected != current.spec_revision:
            raise SDDError("Specification missing or changed since preview; review it again.")
        if not reviewer.strip():
            raise SDDError("Human reviewer identity is required")
        data = records(root, change)
        data["approval"] = {"reviewer": reviewer, "revision": expected, "at": now()}
        persist(root, change, data, "human-spec-approved")


def begin_task(root: Path, change: str, task_id: str, implementer: str) -> None:
    with workflow_lock(root):
        current = status(root, change)
        if current.phase != "implementation" or current.task != task_id:
            raise SDDError("This task is not eligible; inspect workflow status")
        if not implementer.strip():
            raise SDDError("Provide the implementer session ID")
        data = records(root, change)
        task = data["tasks"].get(task_id, {})
        if task.get("active") and task.get("plan") == current.plan_revision:
            if task["implementer"] != implementer:
                raise SDDError("Active task already belongs to a different implementer session")
            return
        data["tasks"][task_id] = {
            "active": True,
            "baseline": code_files(root),
            "implementer": implementer,
            "plan": current.plan_revision,
            "previous_files": task.get("files", {}),
        }
        persist(root, change, data, f"task-started:{task_id}")


def submit_review(
    root: Path, change: str, kind: str, review: ReviewResult, task_id: str | None = None
) -> None:
    with workflow_lock(root):
        if kind not in REVIEW_KINDS:
            raise SDDError("Unknown review kind")
        current = status(root, change)
        expected = current.plan_revision if kind == "plan" else current.revision
        if review.revision != expected:
            raise SDDError("Review is stale; code or artifacts changed")
        phases = {
            "plan": "plan-review",
            "spec": "implementation",
            "code": "implementation",
            "security": "security-review",
            "final": "final-review",
        }
        if current.phase != phases[kind]:
            raise SDDError(f"Cannot record {kind} review in {current.phase}")
        data = records(root, change)
        key = kind
        round_key = kind
        if kind in ("security", "final") and (
            review.reviewer.strip() in data.get("implementers", []) or any(
                t.get("implementer") == review.reviewer for t in data["tasks"].values()
            )
        ):
            raise SDDError("Whole-change reviews must use independent sessions")
        if kind in ("spec", "code"):
            if task_id != current.task or not data["tasks"].get(task_id, {}).get("active"):
                raise SDDError("Begin the eligible task before recording reviews")
            task = data["tasks"][task_id]
            if review.reviewer == task["implementer"]:
                raise SDDError("Review must use an independent session")
            other = "code" if kind == "spec" else "spec"
            peer = data["reviews"].get(f"{task_id}:{other}", {})
            if peer.get("reviewer") == review.reviewer:
                raise SDDError("Spec and code reviews require distinct reviewer sessions")
            key = f"{task_id}:{kind}"
            round_key = str(task_id)
        previous = data["reviews"].get(key)
        if previous and previous["revision"] == expected:
            if previous == asdict(review):
                return
            raise SDDError(
                "A verdict is already recorded for this revision; fix the inputs before retrying"
            )
        data["reviews"][key] = asdict(review)
        if review.verdict == "FAIL":
            rounds = data["rounds"].setdefault(round_key, [])
            if expected not in rounds:
                rounds.append(expected)  # Concurrent reviewers share one repair round.
        persist(root, change, data, f"review:{key}:{review.verdict}")


def complete_task(root: Path, change: str, task_id: str) -> None:
    with workflow_lock(root):
        current = status(root, change)
        if current.phase != "task-completion" or current.task != task_id:
            raise SDDError("Both current task reviews must pass before completion")
        data = records(root, change)
        task = data["tasks"][task_id]
        files = code_files(root)
        baseline = task["baseline"]
        task["files"] = {
            p: files.get(p, "deleted")
            for p in set(files) | set(baseline) | set(task.get("previous_files", {}))
            if files.get(p) != baseline.get(p) or p in task.get("previous_files", {})
        }
        task.update({"accepted": True, "active": False, "revision": current.revision})
        persist(root, change, data, f"task-completed:{task_id}")
        task_file = change_path(root, change) / "tasks.md"
        text = task_file.read_text(encoding="utf-8")
        text = re.sub(
            rf"(^\s*- )\[ \](\s+{re.escape(task_id)}\s)", r"\1[x]\2", text, flags=re.MULTILINE
        )
        atomic_write(task_file, text)


def _lane_checks(
    lane: str, configured: list[dict[str, Any]], verification: Any,
) -> list[dict[str, Any]]:
    if not isinstance(verification, dict):
        raise SDDError("Supply verification with the application suite or evidence of its absence")
    extra = verification.get("additional_checks", [])
    if not isinstance(extra, list):
        raise SDDError("additional_checks must be a list of named commands")
    commands = {check["name"]: check.copy() for check in configured}
    for check in extra:
        if not isinstance(check, dict):
            raise SDDError("Each additional check must be a named command")
        name, argv = check.get("name"), check.get("argv")
        timeout = check.get("timeout", 300)
        if not isinstance(name, str) or not name.strip() or name in commands:
            raise SDDError("Additional checks need unique non-empty names")
        if not isinstance(argv, list) or not argv or not all(
            isinstance(arg, str) and arg and "\0" not in arg for arg in argv
        ):
            raise SDDError("Additional check argv must be a non-empty argument list")
        if type(timeout) is not int or timeout <= 0:
            raise SDDError("Additional check timeout must be a positive integer")
        commands[name] = {"name": name, "argv": argv, "timeout": timeout, "required": True}
    _require_evidence(
        commands, verification.get("application_tests", []),
        verification.get("no_application_tests", ""), "Application test",
    )
    if lane == "fix":
        _require_evidence(
            commands, verification.get("regression_checks", []),
            verification.get("regression_evidence", ""), "Fix regression",
        )
    return list(commands.values())


def _require_evidence(
    commands: dict[str, dict[str, Any]], names: Any, explanation: Any, label: str,
) -> None:
    if (not isinstance(names, list)
        or not all(isinstance(name, str) and name in commands for name in names)
        or not isinstance(explanation, str)
        or bool(names) == bool(explanation.strip())
    ):
        raise SDDError(f"{label} evidence must name check commands or supply an explanation")
    for name in names:
        commands[name]["required"] = True


def read_verification(path: Path) -> dict[str, Any]:
    data = read_json(path)
    if not isinstance(data, dict):
        raise SDDError("The verification file must contain a JSON object")
    return data


def run_checks(root: Path, change: str, verification: Any = None) -> dict[str, Any]:
    start = status(root, change)
    configured = load(root)["checks"]
    results: list[dict[str, Any]] = []
    light = start.lane != "feature"
    if light:
        if start.phase not in ("verification", "final-review", "completed"):
            raise SDDError(f"Cannot run checks in {start.phase}")
        data = records(root, change)
        inputs = _lane_inputs(root, data, code_files(root, include_workflow=True))
        if verification is None:
            verification = data.get("checks", {}).get("verification")
        commands = _lane_checks(start.lane, configured, verification)
    else:
        if verification is not None:
            raise SDDError("Additional verification inputs apply to Fix and Small Change")
        commands = [*configured, {
            "name": "openspec-validate",
            "argv": ["openspec", "validate", change, "--strict"],
            "required": True,
        }]
    for check in commands:
        result = run(check["argv"], root, timeout=check.get("timeout", 300))
        results.append(
            {
                "name": check["name"],
                "required": check.get("required", True),
                "code": result.code,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }
        )
        if light:
            results[-1]["argv"] = check["argv"]
    with workflow_lock(root):
        if revision(root, change) != start.revision:
            raise SDDError(
                "Checks changed inputs or files changed concurrently; rerun against stable inputs"
            )
        data = records(root, change)
        report = {
            "revision": start.revision,
            "at": now(),
            "passed": all(r["code"] == 0 for r in results if r["required"]),
            "results": [
                {k: v for k, v in r.items() if k not in ("stdout", "stderr")} for r in results
            ],
        }
        output = json.dumps(results, indent=2, ensure_ascii=False) + "\n"
        if light:
            report["inputs"] = inputs
            report["verification"] = verification
            report["output_digest"] = digest(output)
            evidence = {k: v for k, v in report.items() if k not in ("at", "revision")}
            report["revision"] = digest(json.dumps(evidence, sort_keys=True))
        data["checks"] = report
        # Write logs first. An interrupted write leaves stale evidence, never a
        # current verdict backed by missing or mismatched command output.
        atomic_write(_check_log_path(root, change), output)
        persist(root, change, data, "checks-completed")
    return report


def list_changes(root: Path) -> list[WorkflowState]:
    openspec = safe_path(root, "openspec/changes")
    local = safe_path(root, ".sdd/runs/changes")
    names = {p.name for p in openspec.glob("*") if p.is_dir() and p.name != "archive"}
    for path in local.glob("*.json"):
        lane = _lane_record(root, path.stem).get("lane")
        if lane != "feature" or not any((openspec / "archive").glob(f"*-{path.stem}")):
            names.add(path.stem)
    return [status(root, name) for name in sorted(names)]


def main() -> None:
    import argparse

    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=[
        "status", "start", "fix-spec", "begin-change", "pause-scope", "resolve-scope",
        "preference", "approve", "begin", "complete", "review", "checks",
    ])
    parser.add_argument("change")
    parser.add_argument("values", nargs="*")
    parser.add_argument("--reviewer", default="")
    parser.add_argument("--revision", default="")
    parser.add_argument("--task", default=None)
    parser.add_argument("--verification", type=Path)
    args = parser.parse_args()

    def values(count: int, help_text: str) -> list[str]:
        if len(args.values) != count:
            parser.error(help_text)
        return args.values

    if args.action == "status":
        print(json.dumps(asdict(status(root, args.change)), indent=2))
    elif args.action == "start":
        lane, scope = values(2, "start requires a lane and scope")
        start_lane(root, args.change, lane, scope)
    elif args.action == "fix-spec":
        path, = values(1, "fix-spec requires a file containing the short fix specification")
        set_fix_spec(root, args.change, Path(path).read_text(encoding="utf-8"))
    elif args.action == "begin-change":
        session, = values(1, "begin-change requires an implementer session ID")
        begin_change(root, args.change, session)
    elif args.action == "pause-scope":
        reason, = values(1, "pause-scope requires a reason")
        pause_scope(root, args.change, reason)
    elif args.action == "resolve-scope":
        decision, = values(1, "resolve-scope requires the user's decision")
        resolve_scope(root, args.change, decision, args.revision)
    elif args.action == "preference":
        choice, = values(1, "preference requires yes or no")
        set_brainstorming(root, args.change, choice)
    elif args.action == "approve":
        approve(root, args.change, args.reviewer, args.revision)
    elif args.action == "begin":
        task_id, session = values(2, "begin requires task ID and implementer session ID")
        begin_task(root, args.change, task_id, session)
    elif args.action == "complete":
        task_id, = values(1, "complete requires a task ID")
        complete_task(root, args.change, task_id)
    elif args.action == "review":
        kind, path = values(2, "review requires kind and report path")
        report = read_json(Path(path), {})
        if not isinstance(report, dict):
            raise SDDError("Review file must contain a JSON object")
        submit_review(root, args.change, kind, ReviewResult.parse(report), args.task)
    elif args.action == "checks":
        verification = read_verification(args.verification) if args.verification else None
        print(json.dumps(run_checks(root, args.change, verification), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (SDDError, OSError) as exc:
        raise SystemExit(f"Error: {exc}") from None
