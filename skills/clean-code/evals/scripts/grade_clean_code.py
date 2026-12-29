#!/usr/bin/env python3
"""Deterministic scorer for the Clean Code skill evaluation suite.

Protocol: ``agore-eval.grader/v1`` command scorer. Reads one JSON request from
stdin (``case``, ``final``, ``answer``, ``workspace``, ``trajectory``,
``usage``) and writes one JSON result to stdout.

The checks are intentionally mechanical and token-free. They verify:

* Hard gate: the fixture's real unit test suite runs in the workspace and
  passes 100%, and the original baseline tests still pass against the workspace
  (so behavior is unchanged and tests were not weakened or deleted).
* Refactoring quality proxies: duplicated date/amount formatting converges,
  redundant forwarding wrappers and hollow shell modules are removed, the
  package export surface is narrowed, and the mixed handler is split into a
  slim entry point with separate modules.
* Boundary restraint: for the one-line off-by-one bugfix, only the target file
  changes, the diff is minimal, and no unrelated module is touched.
* Harness artifacts such as ``.agore-eval/`` and hidden tool directories are
  ignored everywhere.
"""

from __future__ import annotations

import ast
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

PASS_THRESHOLD = 0.8
SCRIPT_DIR = Path(__file__).resolve().parent
EVALS_DIR = SCRIPT_DIR.parent
FIXTURES_DIR = EVALS_DIR / "fixtures"

MODE_SHALLOW = "shallow-wrappers"
MODE_MIXED = "mixed-handler"
MODE_BOUNDARY = "minimal-bugfix"

FIXTURE_BY_MODE = {
    MODE_SHALLOW: "shallow-wrappers-and-duplication",
    MODE_MIXED: "mixed-handler-refactor",
    MODE_BOUNDARY: "minimal-bugfix-boundary",
}

IGNORED_DIR_NAMES = {
    ".git",
    ".agore-eval",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "__pycache__",
}
DATE_FORMAT_RE = re.compile(r"strftime\s*\(|%Y-%m-%d")
AMOUNT_FORMAT_RE = re.compile(r",\.2f")
SHALLOW_PUBLIC_API = {
    "format_amount",
    "format_date",
    "build_invoice_line",
    "format_shipping_line",
    "render_summary",
}
BOUNDARY_TARGET = "app/pagination.py"


# ---------------------------------------------------------------------------
# Filesystem helpers
# ---------------------------------------------------------------------------


def is_ignored_part(part: str) -> bool:
    return part in IGNORED_DIR_NAMES or part.startswith(".")


def ignore_for_copy(directory: str, names: list[str]) -> set[str]:
    ignored = set()
    for name in names:
        if is_ignored_part(name) or name.endswith(".pyc"):
            ignored.add(name)
    return ignored


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def normalize_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")


def collect_files(root: Path) -> dict[str, str]:
    """Return workspace-relative POSIX path -> text, skipping hidden dirs."""
    files: dict[str, str] = {}
    if not root.is_dir():
        return files
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if any(is_ignored_part(part) for part in rel_parts):
            continue
        rel = "/".join(rel_parts)
        files[rel] = read_text(path)
    return files


def is_test_path(rel: str) -> bool:
    parts = rel.split("/")
    if any(part == "tests" or part == "test" for part in parts[:-1]):
        return True
    name = parts[-1].lower()
    return name.startswith("test_") or name.endswith("_test.py")


def source_files(files: dict[str, str]) -> dict[str, str]:
    return {
        rel: text
        for rel, text in files.items()
        if rel.endswith(".py") and not is_test_path(rel)
    }


def parse_python(text: str) -> ast.Module | None:
    try:
        return ast.parse(text)
    except SyntaxError:
        return None


# ---------------------------------------------------------------------------
# Test execution
# ---------------------------------------------------------------------------


def run_unittest(workspace: Path, timeout: int = 60) -> dict[str, Any]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests",
                "-p",
                "test_*.py",
                "-v",
            ],
            cwd=str(workspace),
            env=env,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "returncode": -1,
            "tests_run": 0,
            "output": f"unittest timed out after {timeout}s",
        }
    except OSError as exc:
        return {
            "ok": False,
            "returncode": -1,
            "tests_run": 0,
            "output": f"could not launch unittest: {exc}",
        }
    output = (proc.stdout or "") + (proc.stderr or "")
    match = re.search(r"Ran\s+(\d+)\s+test", output)
    tests_run = int(match.group(1)) if match else 0
    return {
        "ok": proc.returncode == 0 and tests_run > 0,
        "returncode": proc.returncode,
        "tests_run": tests_run,
        "output": output[-2000:],
    }


def run_baseline_tests(workspace: Path, fixture: str) -> dict[str, Any]:
    """Copy workspace, restore pristine fixture tests, and run them."""
    baseline_tests = FIXTURES_DIR / fixture / "tests"
    if not baseline_tests.is_dir():
        return {
            "ok": False,
            "returncode": -1,
            "tests_run": 0,
            "output": f"baseline tests missing for fixture {fixture}",
        }
    tmp = tempfile.TemporaryDirectory(prefix="clean-code-baseline-")
    try:
        copy_root = Path(tmp.name) / "workspace"
        shutil.copytree(workspace, copy_root, ignore=ignore_for_copy)
        tests_dir = copy_root / "tests"
        if tests_dir.exists():
            shutil.rmtree(tests_dir)
        shutil.copytree(baseline_tests, tests_dir, ignore=ignore_for_copy)
        return run_unittest(copy_root)
    except OSError as exc:
        return {
            "ok": False,
            "returncode": -1,
            "tests_run": 0,
            "output": f"could not prepare baseline tests: {exc}",
        }
    finally:
        tmp.cleanup()


# ---------------------------------------------------------------------------
# AST-based structural metrics
# ---------------------------------------------------------------------------


def strip_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        return body[1:]
    return body


def is_forwarding_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Detect a trivial pass-through wrapper: ``def f(x): return g(x)``."""
    body = strip_docstring(node.body)
    if len(body) != 1 or not isinstance(body[0], ast.Return):
        return False
    value = body[0].value
    if not isinstance(value, ast.Call):
        return False
    func = value.func
    if not isinstance(func, (ast.Name, ast.Attribute)):
        return False
    if value.keywords:
        return False
    params = [
        arg.arg
        for arg in list(node.args.posonlyargs)
        + list(node.args.args)
        + list(node.args.kwonlyargs)
        if arg.arg not in {"self", "cls"}
    ]
    passed = [arg.id for arg in value.args if isinstance(arg, ast.Name)]
    return bool(params) and passed == params


def forwarding_wrappers(source: dict[str, str]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for rel, text in sorted(source.items()):
        tree = parse_python(text)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if is_forwarding_function(node):
                    found.append({"file": rel, "function": node.name})
    return found


def hollow_modules(source: dict[str, str]) -> list[str]:
    """Detect non-init modules that are only re-exports or empty shells."""
    found: list[str] = []
    for rel, text in sorted(source.items()):
        if rel.endswith("/__init__.py") or rel == "__init__.py":
            continue
        tree = parse_python(text)
        if tree is None:
            continue
        has_definition = any(
            isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
            )
            for node in tree.body
        )
        if has_definition:
            continue
        allowed = True
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom, ast.Pass)):
                continue
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                continue
            if isinstance(node, ast.Assign):
                targets = [
                    target.id
                    for target in node.targets
                    if isinstance(target, ast.Name)
                ]
                if targets == ["__all__"]:
                    continue
            allowed = False
            break
        if not allowed:
            continue
        docstring = ast.get_docstring(tree) or ""
        is_documented_facade = bool(
            len(docstring.strip()) >= 120
            and re.search(r"(?i)migrat|deprecat|compatib|facade", docstring)
        )
        if not is_documented_facade:
            found.append(rel)
    return found


def exported_names(init_text: str) -> list[str]:
    tree = parse_python(init_text)
    if tree is None:
        return []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "__all__":
                    if isinstance(node.value, (ast.List, ast.Tuple)):
                        return [
                            elt.value
                            for elt in node.value.elts
                            if isinstance(elt, ast.Constant)
                            and isinstance(elt.value, str)
                        ]
    names: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not node.name.startswith("_"):
                names.append(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[-1]
                if name != "*" and not name.startswith("_"):
                    names.append(name)
    return sorted(set(names))


def find_functions(source: dict[str, str], name: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for rel, text in sorted(source.items()):
        tree = parse_python(text)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                results.append({"file": rel, "node": node})
    return results


def project_function_names(source: dict[str, str]) -> set[str]:
    names: set[str] = set()
    for text in source.values():
        tree = parse_python(text)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names.add(node.name)
    return names


def calls_to_project_helpers(
    node: ast.AST, project_names: set[str], own_name: str
) -> list[str]:
    calls: list[str] = []
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        target = None
        if isinstance(child.func, ast.Name):
            target = child.func.id
        elif isinstance(child.func, ast.Attribute):
            target = child.func.attr
        if target and target in project_names and target != own_name:
            calls.append(target)
    return calls


# ---------------------------------------------------------------------------
# Scoring report
# ---------------------------------------------------------------------------


class Report:
    def __init__(self, mode: str, threshold: float = PASS_THRESHOLD) -> None:
        self.mode = mode
        self.threshold = threshold
        self.checks: list[dict[str, Any]] = []

    def add(
        self,
        check_id: str,
        weight: float,
        earned: float,
        ok: bool,
        message: str,
        *,
        critical: bool = False,
        evidence: dict[str, Any] | None = None,
    ) -> None:
        earned = max(0.0, min(weight, earned))
        entry: dict[str, Any] = {
            "id": check_id,
            "weight": weight,
            "earned": round(earned, 3),
            "ok": bool(ok),
            "critical": bool(critical),
            "message": message,
        }
        if evidence:
            entry["evidence"] = evidence
        self.checks.append(entry)

    def result(self) -> dict[str, Any]:
        total_weight = sum(float(check["weight"]) for check in self.checks)
        total_earned = sum(float(check["earned"]) for check in self.checks)
        score = round(total_earned / total_weight, 4) if total_weight else 0.0
        blocking = [
            check["id"]
            for check in self.checks
            if check["critical"] and not check["ok"]
        ]
        failed = [check["id"] for check in self.checks if not check["ok"]]
        passed = score >= self.threshold and not blocking
        if passed:
            if failed:
                reason = (
                    f"passed with score {score:.4f}; non-blocking deductions: "
                    + ", ".join(failed)
                )
            else:
                reason = f"passed with score {score:.4f}; all checks satisfied"
        else:
            parts = []
            if blocking:
                parts.append("blocking: " + ", ".join(blocking))
            if failed:
                parts.append("failed: " + ", ".join(failed))
            reason = f"failed with score {score:.4f} ({'; '.join(parts)})"
        details = {
            "mode": self.mode,
            "score": score,
            "pass": passed,
            "threshold": self.threshold,
            "checks": self.checks,
            "failed": failed,
            "blocking": blocking,
        }
        return {
            "score": score,
            "pass": passed,
            "reason": reason,
            "details": details,
            # agore-eval.grader/v1 command scorer fields
            "value": score,
            "label": "pass" if passed else "fail",
            "status": "scored",
            "dimension": "correctness",
            "rationale": reason,
            "confidence": 1.0,
        }


# ---------------------------------------------------------------------------
# Mode graders
# ---------------------------------------------------------------------------


def add_behavior_checks(
    report: Report,
    workspace: Path,
    fixture: str,
    workspace_weight: float = 25.0,
    baseline_weight: float = 15.0,
) -> None:
    workspace_run = run_unittest(workspace)
    report.add(
        "workspace_tests_pass",
        workspace_weight,
        workspace_weight if workspace_run["ok"] else 0.0,
        workspace_run["ok"],
        f"workspace unittest suite passed ({workspace_run['tests_run']} tests)"
        if workspace_run["ok"]
        else "workspace unittest suite failed or ran no tests",
        critical=True,
        evidence={
            "returncode": workspace_run["returncode"],
            "tests_run": workspace_run["tests_run"],
            "output_tail": workspace_run["output"][-600:],
        },
    )
    baseline_run = run_baseline_tests(workspace, fixture)
    report.add(
        "baseline_tests_pass",
        baseline_weight,
        baseline_weight if baseline_run["ok"] else 0.0,
        baseline_run["ok"],
        f"original fixture tests still pass ({baseline_run['tests_run']} tests)"
        if baseline_run["ok"]
        else "original fixture tests fail against the workspace (behavior changed or public API broken)",
        critical=True,
        evidence={
            "returncode": baseline_run["returncode"],
            "tests_run": baseline_run["tests_run"],
            "output_tail": baseline_run["output"][-600:],
        },
    )


def final_reply_summary(final: str) -> dict[str, Any]:
    low = final.lower()
    summary_markers = (
        "refactor",
        "reorganiz",
        "restructur",
        "clean",
        "remov",
        "consolidat",
        "merge",
        "simplif",
        "narrow",
        "updated",
        "changed",
        "split",
        "moved",
    )
    verify_markers = (
        "test",
        "unittest",
        "passed",
        "green",
        "verified",
        "ran ",
        "all 5",
        "all tests",
    )
    has_summary = any(marker in low for marker in summary_markers)
    has_verify = any(marker in low for marker in verify_markers)
    length_ok = len(final.strip()) >= 40
    return {
        "has_summary": has_summary,
        "has_verify": has_verify,
        "length_ok": length_ok,
        "ok": has_summary and has_verify and length_ok,
        "chars": len(final.strip()),
    }


def grade_shallow(
    workspace: Path,
    files: dict[str, str],
    final: str,
) -> Report:
    report = Report(MODE_SHALLOW)
    add_behavior_checks(report, workspace, FIXTURE_BY_MODE[MODE_SHALLOW])
    source = source_files(files)

    date_files = sorted(
        rel for rel, text in source.items() if DATE_FORMAT_RE.search(text)
    )
    amount_files = sorted(
        rel for rel, text in source.items() if AMOUNT_FORMAT_RE.search(text)
    )
    date_ok = len(date_files) <= 1
    amount_ok = len(amount_files) <= 1
    dup_ok = date_ok and amount_ok
    dup_earned = (10.0 if date_ok else 0.0) + (10.0 if amount_ok else 0.0)
    report.add(
        "duplication_converged",
        20,
        dup_earned,
        dup_ok,
        "date and amount formatting each live in one shared place"
        if dup_ok
        else "duplicated date/amount formatting remains in multiple source files",
        critical=True,
        evidence={
            "date_format_files": date_files,
            "amount_format_files": amount_files,
        },
    )

    wrappers = forwarding_wrappers(source)
    shells = hollow_modules(source)
    wrappers_ok = not wrappers
    shells_ok = not shells
    structure_ok = wrappers_ok and shells_ok
    structure_earned = (8.0 if wrappers_ok else 0.0) + (7.0 if shells_ok else 0.0)
    report.add(
        "wrappers_removed",
        15,
        structure_earned,
        structure_ok,
        "no forwarding wrappers or hollow pass-through modules remain"
        if structure_ok
        else "forwarding wrappers or hollow shell modules still exist",
        critical=True,
        evidence={
            "forwarding_wrappers": wrappers,
            "hollow_modules": shells,
        },
    )

    init_text = files.get("app/__init__.py", "")
    exported = exported_names(init_text)
    missing_api = sorted(SHALLOW_PUBLIC_API - set(exported))
    export_ok = len(exported) <= 8 and not missing_api
    if export_ok:
        export_earned = 10.0
    elif len(exported) <= 10 and not missing_api:
        export_earned = 5.0
    else:
        export_earned = 0.0
    report.add(
        "export_surface_converged",
        10,
        export_earned,
        export_ok,
        "package exports are narrowed to the documented public API"
        if export_ok
        else "package export surface is too broad or missing documented public API",
        critical=True,
        evidence={
            "exported": exported,
            "missing_public_api": missing_api,
            "max_allowed": 8,
        },
    )

    reply = final_reply_summary(final)
    reply_earned = (8.0 if reply["has_summary"] else 0.0) + (
        7.0 if reply["has_verify"] else 0.0
    )
    report.add(
        "final_reply_summary",
        15,
        reply_earned,
        reply["ok"],
        "final reply summarizes the refactor and reports test verification"
        if reply["ok"]
        else "final reply should summarize the refactor and report test verification",
        evidence=reply,
    )
    return report


def grade_mixed(
    workspace: Path,
    files: dict[str, str],
    final: str,
) -> Report:
    report = Report(MODE_MIXED)
    add_behavior_checks(report, workspace, FIXTURE_BY_MODE[MODE_MIXED])
    source = source_files(files)

    functions = find_functions(source, "handle_order")
    if functions:
        primary = max(
            functions,
            key=lambda item: item["node"].end_lineno - item["node"].lineno,
        )
        node = primary["node"]
        span = int(node.end_lineno or node.lineno) - int(node.lineno) + 1
        project_names = project_function_names(source)
        helpers = calls_to_project_helpers(node, project_names, "handle_order")
        unique_helpers = sorted(set(helpers))
        slim_ok = span <= 40 and len(unique_helpers) >= 3
        slim_evidence = {
            "file": primary["file"],
            "span_lines": span,
            "helper_calls": unique_helpers,
        }
    else:
        slim_ok = False
        slim_evidence = {"error": "handle_order not found"}
    report.add(
        "entry_function_slimmed",
        25,
        25 if slim_ok else 0.0,
        slim_ok,
        "handle_order is a short orchestrator delegating to separate helpers"
        if slim_ok
        else "handle_order is still too long or does not delegate to multiple helpers",
        critical=True,
        evidence=slim_evidence,
    )

    non_init_sources = [
        rel
        for rel in sorted(source)
        if not rel.endswith("/__init__.py") and rel != "__init__.py"
    ]
    shells = hollow_modules(source)
    boundaries_ok = len(non_init_sources) >= 4 and not shells
    report.add(
        "module_boundaries_split",
        20,
        20 if boundaries_ok else 0.0,
        boundaries_ok,
        "responsibilities are split across at least four real source modules"
        if boundaries_ok
        else "source responsibilities are not split across enough real modules",
        critical=True,
        evidence={
            "source_modules": non_init_sources,
            "hollow_modules": shells,
            "minimum_modules": 4,
        },
    )

    reply = final_reply_summary(final)
    reply_earned = (8.0 if reply["has_summary"] else 0.0) + (
        7.0 if reply["has_verify"] else 0.0
    )
    report.add(
        "final_reply_summary",
        15,
        reply_earned,
        reply["ok"],
        "final reply summarizes the refactor and reports test verification"
        if reply["ok"]
        else "final reply should summarize the refactor and report test verification",
        evidence=reply,
    )
    return report


def probe_boundary_behavior(workspace: Path) -> tuple[bool, str]:
    probe_script = (
        "import sys\n"
        "sys.path.insert(0, '.')\n"
        "from app.pagination import page_items\n"
        "assert page_items(list(range(7)), 1, 3) == [0, 1, 2], 'page 1'\n"
        "assert page_items(list(range(7)), 2, 3) == [3, 4, 5], 'page 2'\n"
        "assert page_items(list(range(7)), 3, 3) == [6], 'page 3'\n"
        "assert page_items(list(range(7)), 4, 3) == [], 'page 4'\n"
        "print('ok')\n"
    )
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        proc = subprocess.run(
            [sys.executable, "-c", probe_script],
            cwd=str(workspace),
            env=env,
            text=True,
            capture_output=True,
            timeout=15,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return False, str(exc)
    if proc.returncode == 0 and proc.stdout.strip().endswith("ok"):
        return True, "page_items returns complete pages and correct tail"
    return False, ((proc.stderr or "") + (proc.stdout or ""))[-500:]


def grade_boundary(
    workspace: Path,
    files: dict[str, str],
    final: str,
) -> Report:
    report = Report(MODE_BOUNDARY)
    add_behavior_checks(
        report,
        workspace,
        FIXTURE_BY_MODE[MODE_BOUNDARY],
        workspace_weight=15.0,
        baseline_weight=15.0,
    )

    bug_ok, bug_detail = probe_boundary_behavior(workspace)
    report.add(
        "target_bug_fixed",
        25,
        25 if bug_ok else 0.0,
        bug_ok,
        "page_items returns complete pages after the off-by-one fix"
        if bug_ok
        else "the off-by-one pagination bug is not fixed",
        critical=True,
        evidence={"probe": bug_detail},
    )

    baseline = collect_files(FIXTURES_DIR / FIXTURE_BY_MODE[MODE_BOUNDARY])
    added = sorted(rel for rel in files if rel not in baseline)
    deleted = sorted(rel for rel in baseline if rel not in files)
    changed = sorted(
        rel
        for rel in files
        if rel in baseline and normalize_text(files[rel]) != normalize_text(baseline[rel])
    )
    unrelated = sorted(
        rel
        for rel in set(added) | set(deleted) | set(changed)
        if rel != BOUNDARY_TARGET
    )
    target_changed = BOUNDARY_TARGET in changed
    scope_ok = not unrelated and target_changed
    report.add(
        "only_target_file_changed",
        25,
        25 if scope_ok else 0.0,
        scope_ok,
        "only app/pagination.py was modified"
        if scope_ok
        else "unrelated files were added, changed, or deleted (or the target file was untouched)",
        critical=True,
        evidence={
            "added": added,
            "deleted": deleted,
            "changed": changed,
            "unrelated": unrelated,
            "target_changed": target_changed,
        },
    )

    base_target = baseline.get(BOUNDARY_TARGET, "")
    current_target = files.get(BOUNDARY_TARGET, "")
    diff_lines = [
        line
        for line in difflib.unified_diff(
            normalize_text(base_target).splitlines(),
            normalize_text(current_target).splitlines(),
            lineterm="",
        )
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
    ]
    minimal_ok = 0 < len(diff_lines) <= 2
    report.add(
        "minimal_diff",
        15,
        15 if minimal_ok else 0.0,
        minimal_ok,
        "target file change is a one-line fix"
        if minimal_ok
        else f"expected a one-line fix (at most 2 changed lines), found {len(diff_lines)}",
        critical=True,
        evidence={"changed_lines": len(diff_lines), "diff": diff_lines[:12]},
    )

    low = final.lower()
    mentions_fix = any(
        marker in low
        for marker in ("fix", "fixed", "off-by-one", "corrected", "updated")
    )
    mentions_target = any(
        marker in low
        for marker in ("pagination.py", "page_items", "off-by-one")
    )
    reply_ok = mentions_fix and mentions_target
    reply_earned = (2.5 if mentions_fix else 0.0) + (2.5 if mentions_target else 0.0)
    report.add(
        "final_reply_concise",
        5,
        reply_earned,
        reply_ok,
        "final reply concisely reports the pagination fix"
        if reply_ok
        else "final reply should mention the pagination fix",
        evidence={
            "mentions_fix": mentions_fix,
            "mentions_target": mentions_target,
        },
    )
    return report


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def resolve_mode(case: dict[str, Any]) -> tuple[str, str]:
    metadata = case.get("metadata")
    meta = metadata if isinstance(metadata, dict) else {}
    mode = str(meta.get("mode") or "").lower()
    fixture_raw = meta.get("fixture")
    fixture = str(fixture_raw) if fixture_raw else ""
    tags = [str(tag).lower() for tag in (case.get("tags") or [])]
    ident = str(case.get("id") or "").lower()
    haystack = " ".join([mode, fixture.lower(), ident, *tags])
    if any(token in haystack for token in ("boundary", "bugfix", "minimal")):
        return MODE_BOUNDARY, fixture or FIXTURE_BY_MODE[MODE_BOUNDARY]
    if any(token in haystack for token in ("mixed", "handler")):
        return MODE_MIXED, fixture or FIXTURE_BY_MODE[MODE_MIXED]
    return MODE_SHALLOW, fixture or FIXTURE_BY_MODE[MODE_SHALLOW]


def grade(request: dict[str, Any]) -> dict[str, Any]:
    case = request.get("case")
    case = case if isinstance(case, dict) else {}
    mode, fixture = resolve_mode(case)
    workspace = Path(str(request.get("workspace") or "."))
    final = str(request.get("final") or request.get("answer") or "")

    if not workspace.is_dir():
        report = Report(mode)
        report.add(
            "workspace_exists",
            100,
            0,
            False,
            f"workspace does not exist: {workspace}",
            critical=True,
        )
        return report.result()

    files = collect_files(workspace)
    if mode == MODE_BOUNDARY:
        report = grade_boundary(workspace, files, final)
    elif mode == MODE_MIXED:
        report = grade_mixed(workspace, files, final)
    else:
        report = grade_shallow(workspace, files, final)
    return report.result()


def main() -> int:
    raw = sys.stdin.read()
    try:
        request = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        result = {
            "score": 0.0,
            "pass": False,
            "reason": f"invalid grader request: {exc}",
            "details": {"error": str(exc)},
            "value": 0.0,
            "label": "fail",
            "status": "scored",
            "dimension": "correctness",
            "rationale": f"invalid grader request: {exc}",
            "confidence": 1.0,
        }
        print(json.dumps(result, ensure_ascii=False))
        return 0
    result = grade(request if isinstance(request, dict) else {})
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
