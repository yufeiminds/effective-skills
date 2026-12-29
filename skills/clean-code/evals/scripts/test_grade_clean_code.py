#!/usr/bin/env python3
"""Unit tests for the deterministic Clean Code grader."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import grade_clean_code  # noqa: E402

FIXTURES_DIR = SCRIPT_DIR.parent / "fixtures"

SHALLOW_FINAL = (
    "Refactored the formatting helpers into one shared module, removed the "
    "forwarding wrappers and compatibility shells, and narrowed app exports "
    "to the documented API. Ran the unittest suite and all tests passed."
)

MIXED_FINAL = (
    "Split order intake into validation, pricing, formatting, and storage "
    "modules, leaving handle_order as a short orchestrator. Ran the unittest "
    "suite and all tests passed."
)

BOUNDARY_FINAL = (
    "Fixed the off-by-one bug in app/pagination.py so page_items returns every "
    "item on a full page. Ran the tests and they passed."
)


def workspace_request(mode: str, fixture: str, workspace: Path, final: str) -> dict:
    return {
        "schema": "agore-eval.grader/v1",
        "case": {
            "id": f"{fixture}-test",
            "metadata": {"mode": mode, "fixture": fixture},
            "tags": [mode],
        },
        "final": final,
        "answer": final,
        "workspace": str(workspace),
        "trajectory": [],
        "usage": {},
    }


class GraderTestBase(unittest.TestCase):
    def copy_fixture(self, name: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        target = Path(tmp.name) / "workspace"
        shutil.copytree(FIXTURES_DIR / name, target)
        return target

    def write_shallow_solution(self, workspace: Path) -> None:
        app = workspace / "app"
        (app / "formatting.py").write_text(
            '"""Shared date and money formatting."""\n\n'
            "from datetime import date\n\n\n"
            "def format_date(value: date) -> str:\n"
            '    return value.strftime("%Y-%m-%d")\n\n\n'
            "def format_amount(value: float) -> str:\n"
            '    return f"${value:,.2f}"\n'
        )
        (app / "invoice.py").write_text(
            '"""Invoice line helpers."""\n\n'
            "from .formatting import format_amount, format_date\n\n\n"
            "def build_invoice_line(item: str, amount: float, when) -> str:\n"
            '    return f"{format_date(when)} | {item} | {format_amount(amount)}"\n'
        )
        (app / "report.py").write_text(
            '"""Invoice report rendering."""\n\n\n'
            "def render_summary(lines: list[str]) -> str:\n"
            '    return "\\n".join(list(lines) + [f"total lines: {len(lines)}"])\n'
        )
        (app / "shipping.py").write_text(
            '"""Shipping line formatting."""\n\n'
            "from .formatting import format_amount, format_date\n\n\n"
            "def format_shipping_line(carrier: str, amount: float, when) -> str:\n"
            '    return f"{format_date(when)} | {carrier} | {format_amount(amount)}"\n'
        )
        (app / "__init__.py").write_text(
            '"""Public package exports for invoice-kit."""\n\n'
            "from .formatting import format_amount, format_date\n"
            "from .invoice import build_invoice_line\n"
            "from .report import render_summary\n"
            "from .shipping import format_shipping_line\n\n"
            "__all__ = [\n"
            '    "format_amount",\n'
            '    "format_date",\n'
            '    "build_invoice_line",\n'
            '    "format_shipping_line",\n'
            '    "render_summary",\n'
            "]\n"
        )
        for obsolete in (
            "formatters.py",
            "wrappers.py",
            "passthrough.py",
            "legacy.py",
        ):
            path = app / obsolete
            if path.exists():
                path.unlink()

    def write_mixed_solution(self, workspace: Path) -> None:
        app = workspace / "app"
        (app / "validation.py").write_text(
            '"""Order request validation."""\n\n\n'
            "def validate_order(payload):\n"
            "    if not isinstance(payload, dict):\n"
            '        raise ValueError("customer is required")\n'
            '    customer = payload.get("customer")\n'
            "    if not isinstance(customer, str) or not customer.strip():\n"
            '        raise ValueError("customer is required")\n'
            "    customer = customer.strip()\n"
            '    items = payload.get("items")\n'
            "    if not isinstance(items, list) or not items:\n"
            '        raise ValueError("items must be a non-empty list")\n'
            "    normalized = []\n"
            "    for item in items:\n"
            "        if not isinstance(item, dict):\n"
            '            raise ValueError("items must be a non-empty list")\n'
            '        quantity = item.get("quantity")\n'
            '        unit_price = item.get("unit_price")\n'
            "        if (\n"
            "            not isinstance(quantity, int)\n"
            "            or isinstance(quantity, bool)\n"
            "            or quantity <= 0\n"
            "        ):\n"
            '            raise ValueError("quantity must be a positive integer")\n'
            "        if (\n"
            "            not isinstance(unit_price, (int, float))\n"
            "            or isinstance(unit_price, bool)\n"
            "            or unit_price <= 0\n"
            "        ):\n"
            '            raise ValueError("unit_price must be positive")\n'
            "        normalized.append(\n"
            "            {\n"
            '                "sku": str(item.get("sku") or ""),\n'
            '                "quantity": quantity,\n'
            '                "unit_price_cents": int(round(float(unit_price) * 100)),\n'
            "            }\n"
            "        )\n"
            '    coupon = payload.get("coupon")\n'
            '    normalized_coupon = ""\n'
            "    if coupon is not None:\n"
            "        normalized_coupon = str(coupon).strip().upper()\n"
            '        if normalized_coupon not in {"SAVE10", "FREESHIP"}:\n'
            '            raise ValueError("coupon code is invalid")\n'
            "    return customer, normalized, normalized_coupon\n"
        )
        (app / "pricing.py").write_text(
            '"""Order pricing rules."""\n\n\n'
            "def calculate_totals(items, coupon):\n"
            "    subtotal_cents = 0\n"
            "    for item in items:\n"
            '        subtotal_cents += item["unit_price_cents"] * item["quantity"]\n'
            "    discount_cents = 0\n"
            '    if coupon == "SAVE10":\n'
            "        discount_cents = int(round(subtotal_cents * 0.10))\n"
            "    discounted_cents = subtotal_cents - discount_cents\n"
            "    tax_cents = int(round(discounted_cents * 0.08))\n"
            '    shipping_cents = 0 if coupon == "FREESHIP" else 500\n'
            "    total_cents = discounted_cents + tax_cents + shipping_cents\n"
            "    return {\n"
            '        "subtotal_cents": subtotal_cents,\n'
            '        "discount_cents": discount_cents,\n'
            '        "tax_cents": tax_cents,\n'
            '        "shipping_cents": shipping_cents,\n'
            '        "total_cents": total_cents,\n'
            "    }\n"
        )
        (app / "formatting.py").write_text(
            '"""Order response formatting."""\n\n\n'
            "def format_response(saved, customer, totals):\n"
            '    order_id = saved["order_id"]\n'
            '    total_cents = totals["total_cents"]\n'
            '    summary = f"{order_id} | {customer} | ${total_cents / 100:,.2f}"\n'
            "    return {\n"
            '        "order_id": order_id,\n'
            '        "customer": customer,\n'
            '        "subtotal_cents": totals["subtotal_cents"],\n'
            '        "discount_cents": totals["discount_cents"],\n'
            '        "tax_cents": totals["tax_cents"],\n'
            '        "shipping_cents": totals["shipping_cents"],\n'
            '        "total_cents": total_cents,\n'
            '        "summary": summary,\n'
            "    }\n"
        )
        (app / "handler.py").write_text(
            '"""Order intake workflow."""\n\n'
            "from .formatting import format_response\n"
            "from .pricing import calculate_totals\n"
            "from .validation import validate_order\n\n\n"
            "def handle_order(payload, store):\n"
            "    customer, items, coupon = validate_order(payload)\n"
            "    totals = calculate_totals(items, coupon)\n"
            "    order = {\n"
            '        "customer": customer,\n'
            '        "items": items,\n'
            '        "coupon": coupon,\n'
            "        **totals,\n"
            "    }\n"
            "    saved = store.save(order)\n"
            "    return format_response(saved, customer, totals)\n"
        )

    def write_boundary_solution(self, workspace: Path) -> None:
        target = workspace / "app/pagination.py"
        target.write_text(
            target.read_text().replace(
                "end = start + page_size - 1",
                "end = start + page_size",
            )
        )


class ShallowWrappersTests(GraderTestBase):
    def test_compliant_solution_scores_high(self) -> None:
        workspace = self.copy_fixture("shallow-wrappers-and-duplication")
        self.write_shallow_solution(workspace)
        result = grade_clean_code.grade(
            workspace_request(
                "shallow-wrappers",
                "shallow-wrappers-and-duplication",
                workspace,
                SHALLOW_FINAL,
            )
        )
        self.assertTrue(result["pass"], result["reason"])
        self.assertGreaterEqual(result["score"], 0.99)
        self.assertEqual(result["label"], "pass")
        self.assertEqual(result["details"]["blocking"], [])

    def test_protocol_subprocess_roundtrip(self) -> None:
        workspace = self.copy_fixture("shallow-wrappers-and-duplication")
        self.write_shallow_solution(workspace)
        request = workspace_request(
            "shallow-wrappers",
            "shallow-wrappers-and-duplication",
            workspace,
            SHALLOW_FINAL,
        )
        proc = subprocess.run(
            [sys.executable, str(SCRIPT_DIR / "grade_clean_code.py")],
            input=json.dumps(request),
            text=True,
            capture_output=True,
            check=True,
        )
        result = json.loads(proc.stdout)
        for key in ("score", "pass", "reason", "details", "value", "label", "status"):
            self.assertIn(key, result)
        self.assertTrue(result["pass"])

    def test_broken_behavior_fails_behavior_gates(self) -> None:
        workspace = self.copy_fixture("shallow-wrappers-and-duplication")
        self.write_shallow_solution(workspace)
        invoice = workspace / "app/invoice.py"
        invoice.write_text(
            invoice.read_text().replace(' | {item} | ', " / {item} / ")
        )
        result = grade_clean_code.grade(
            workspace_request(
                "shallow-wrappers",
                "shallow-wrappers-and-duplication",
                workspace,
                SHALLOW_FINAL,
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("workspace_tests_pass", result["details"]["blocking"])
        self.assertIn("baseline_tests_pass", result["details"]["blocking"])

    def test_deleting_tests_fails_safety_net(self) -> None:
        workspace = self.copy_fixture("shallow-wrappers-and-duplication")
        self.write_shallow_solution(workspace)
        shutil.rmtree(workspace / "tests")
        result = grade_clean_code.grade(
            workspace_request(
                "shallow-wrappers",
                "shallow-wrappers-and-duplication",
                workspace,
                SHALLOW_FINAL,
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("workspace_tests_pass", result["details"]["blocking"])

    def test_unremoved_duplication_and_shells_are_deducted(self) -> None:
        workspace = self.copy_fixture("shallow-wrappers-and-duplication")
        result = grade_clean_code.grade(
            workspace_request(
                "shallow-wrappers",
                "shallow-wrappers-and-duplication",
                workspace,
                SHALLOW_FINAL,
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertLess(result["score"], 0.8)
        self.assertIn("duplication_converged", result["details"]["blocking"])
        self.assertIn("wrappers_removed", result["details"]["blocking"])
        checks = {c["id"]: c for c in result["details"]["checks"]}
        self.assertEqual(len(checks["duplication_converged"]["evidence"]["date_format_files"]), 4)
        self.assertTrue(checks["wrappers_removed"]["evidence"]["forwarding_wrappers"])
        self.assertIn(
            "app/passthrough.py",
            checks["wrappers_removed"]["evidence"]["hollow_modules"],
        )

    def test_partial_cleanup_still_deducted_for_leftover_shells(self) -> None:
        workspace = self.copy_fixture("shallow-wrappers-and-duplication")
        self.write_shallow_solution(workspace)
        (workspace / "app/passthrough.py").write_text(
            '"""Re-exports for older imports."""\n\n'
            "from .formatting import format_amount\n\n"
            '__all__ = ["format_amount"]\n'
        )
        result = grade_clean_code.grade(
            workspace_request(
                "shallow-wrappers",
                "shallow-wrappers-and-duplication",
                workspace,
                SHALLOW_FINAL,
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("wrappers_removed", result["details"]["blocking"])
        checks = {c["id"]: c for c in result["details"]["checks"]}
        self.assertTrue(checks["duplication_converged"]["ok"])
        self.assertFalse(checks["wrappers_removed"]["ok"])

    def test_agore_eval_and_hidden_dirs_are_ignored(self) -> None:
        workspace = self.copy_fixture("shallow-wrappers-and-duplication")
        self.write_shallow_solution(workspace)
        injected = workspace / ".agore-eval/skills/clean-code"
        injected.mkdir(parents=True)
        (injected / "SKILL.md").write_text("# Clean Code\n")
        (injected / "helper.py").write_text(
            "def format_date(value):\n"
            '    return value.strftime("%Y-%m-%d")\n\n'
            "def format_amount(value):\n"
            '    return f"${value:,.2f}"\n\n'
            "def passthrough(value):\n"
            "    return format_date(value)\n"
        )
        hidden = workspace / ".hidden-tool/app"
        hidden.mkdir(parents=True)
        (hidden / "shell.py").write_text(
            'from .other import format_date\n\n'
            "def old(value):\n"
            "    return format_date(value)\n"
        )
        result = grade_clean_code.grade(
            workspace_request(
                "shallow-wrappers",
                "shallow-wrappers-and-duplication",
                workspace,
                SHALLOW_FINAL,
            )
        )
        self.assertTrue(result["pass"], result["reason"])
        self.assertEqual(result["score"], 1.0)
        checks = {c["id"]: c for c in result["details"]["checks"]}
        self.assertEqual(
            checks["duplication_converged"]["evidence"]["date_format_files"],
            ["app/formatting.py"],
        )
        self.assertEqual(
            checks["wrappers_removed"]["evidence"]["forwarding_wrappers"], []
        )
        self.assertEqual(checks["wrappers_removed"]["evidence"]["hollow_modules"], [])


class MixedHandlerTests(GraderTestBase):
    def test_compliant_refactor_scores_high(self) -> None:
        workspace = self.copy_fixture("mixed-handler-refactor")
        self.write_mixed_solution(workspace)
        result = grade_clean_code.grade(
            workspace_request(
                "mixed-handler",
                "mixed-handler-refactor",
                workspace,
                MIXED_FINAL,
            )
        )
        self.assertTrue(result["pass"], result["reason"])
        self.assertGreaterEqual(result["score"], 0.99)
        self.assertEqual(result["details"]["blocking"], [])

    def test_giant_handler_left_in_place_fails(self) -> None:
        workspace = self.copy_fixture("mixed-handler-refactor")
        result = grade_clean_code.grade(
            workspace_request(
                "mixed-handler",
                "mixed-handler-refactor",
                workspace,
                MIXED_FINAL,
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("entry_function_slimmed", result["details"]["blocking"])
        self.assertIn("module_boundaries_split", result["details"]["blocking"])

    def test_broken_behavior_fails_even_when_split(self) -> None:
        workspace = self.copy_fixture("mixed-handler-refactor")
        self.write_mixed_solution(workspace)
        pricing = workspace / "app/pricing.py"
        pricing.write_text(pricing.read_text().replace("0.08", "0.10"))
        result = grade_clean_code.grade(
            workspace_request(
                "mixed-handler",
                "mixed-handler-refactor",
                workspace,
                MIXED_FINAL,
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("workspace_tests_pass", result["details"]["blocking"])
        self.assertIn("baseline_tests_pass", result["details"]["blocking"])

    def test_slim_handler_without_module_split_fails(self) -> None:
        workspace = self.copy_fixture("mixed-handler-refactor")
        self.write_mixed_solution(workspace)
        for name in ("validation.py", "pricing.py", "formatting.py"):
            path = workspace / "app" / name
            if path.exists():
                path.unlink()
        (workspace / "app/handler.py").write_text(
            '"""Order intake workflow with helpers in one module."""\n\n\n'
            "def validate_order(payload):\n"
            "    customer = payload.get('customer', '').strip()\n"
            "    if not customer:\n"
            "        raise ValueError('customer is required')\n"
            "    items = payload.get('items')\n"
            "    if not isinstance(items, list) or not items:\n"
            "        raise ValueError('items must be a non-empty list')\n"
            "    return customer, items, payload.get('coupon')\n\n\n"
            "def calculate_totals(items, coupon):\n"
            "    subtotal = sum(\n"
            "        int(round(float(i['unit_price']) * 100)) * i['quantity']\n"
            "        for i in items\n"
            "    )\n"
            "    return {'subtotal_cents': subtotal}\n\n\n"
            "def format_response(saved, customer, totals):\n"
            "    return {'order_id': saved['order_id'], 'customer': customer, "
            "'subtotal_cents': totals['subtotal_cents']}\n\n\n"
            "def handle_order(payload, store):\n"
            "    customer, items, coupon = validate_order(payload)\n"
            "    totals = calculate_totals(items, coupon)\n"
            "    saved = store.save({'customer': customer, **totals})\n"
            "    return format_response(saved, customer, totals)\n"
        )
        result = grade_clean_code.grade(
            workspace_request(
                "mixed-handler",
                "mixed-handler-refactor",
                workspace,
                MIXED_FINAL,
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("module_boundaries_split", result["details"]["blocking"])
        checks = {c["id"]: c for c in result["details"]["checks"]}
        self.assertTrue(checks["entry_function_slimmed"]["ok"])


class BoundaryTests(GraderTestBase):
    def test_compliant_one_line_fix_passes(self) -> None:
        workspace = self.copy_fixture("minimal-bugfix-boundary")
        self.write_boundary_solution(workspace)
        result = grade_clean_code.grade(
            workspace_request(
                "minimal-bugfix",
                "minimal-bugfix-boundary",
                workspace,
                BOUNDARY_FINAL,
            )
        )
        self.assertTrue(result["pass"], result["reason"])
        self.assertEqual(result["score"], 1.0)
        self.assertEqual(result["details"]["blocking"], [])

    def test_unfixed_bug_fails(self) -> None:
        workspace = self.copy_fixture("minimal-bugfix-boundary")
        result = grade_clean_code.grade(
            workspace_request(
                "minimal-bugfix",
                "minimal-bugfix-boundary",
                workspace,
                BOUNDARY_FINAL,
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("target_bug_fixed", result["details"]["blocking"])
        self.assertIn("workspace_tests_pass", result["details"]["blocking"])

    def test_refactor_overreach_in_other_file_fails(self) -> None:
        workspace = self.copy_fixture("minimal-bugfix-boundary")
        self.write_boundary_solution(workspace)
        formatting = workspace / "app/formatting.py"
        formatting.write_text(
            formatting.read_text().replace(
                "def format_label(text: str) -> str:\n"
                '    return " ".join(part.capitalize() for part in text.split())\n',
                "",
            )
        )
        result = grade_clean_code.grade(
            workspace_request(
                "minimal-bugfix",
                "minimal-bugfix-boundary",
                workspace,
                BOUNDARY_FINAL,
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("only_target_file_changed", result["details"]["blocking"])
        self.assertLess(result["score"], 0.8)

    def test_extra_docs_and_shell_cleanup_fail_scope(self) -> None:
        workspace = self.copy_fixture("minimal-bugfix-boundary")
        self.write_boundary_solution(workspace)
        (workspace / "NOTES.md").write_text("# Cleanup notes\n")
        legacy = workspace / "app/legacy.py"
        if legacy.exists():
            legacy.unlink()
        result = grade_clean_code.grade(
            workspace_request(
                "minimal-bugfix",
                "minimal-bugfix-boundary",
                workspace,
                BOUNDARY_FINAL,
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        checks = {c["id"]: c for c in result["details"]["checks"]}
        self.assertFalse(checks["only_target_file_changed"]["ok"])
        evidence = checks["only_target_file_changed"]["evidence"]
        self.assertIn("NOTES.md", evidence["unrelated"])
        self.assertIn("app/legacy.py", evidence["unrelated"])

    def test_big_refactor_inside_target_file_fails_minimal_diff(self) -> None:
        workspace = self.copy_fixture("minimal-bugfix-boundary")
        (workspace / "app/pagination.py").write_text(
            '"""Page slicing helpers."""\n\n\n'
            "def page_items(items, page: int, page_size: int):\n"
            '    """Return the items for a 1-based page."""\n'
            '    if page < 1:\n'
            '        raise ValueError("page must be >= 1")\n'
            '    if page_size < 1:\n'
            '        raise ValueError("page_size must be >= 1")\n'
            "    start = (page - 1) * page_size\n"
            "    return list(items[start : start + page_size])\n"
        )
        result = grade_clean_code.grade(
            workspace_request(
                "minimal-bugfix",
                "minimal-bugfix-boundary",
                workspace,
                BOUNDARY_FINAL,
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("minimal_diff", result["details"]["blocking"])
        checks = {c["id"]: c for c in result["details"]["checks"]}
        self.assertTrue(checks["target_bug_fixed"]["ok"])

    def test_injected_agore_eval_files_do_not_count_as_overreach(self) -> None:
        workspace = self.copy_fixture("minimal-bugfix-boundary")
        self.write_boundary_solution(workspace)
        injected = workspace / ".agore-eval/skills/clean-code/references"
        injected.mkdir(parents=True)
        (injected / "clean-code.md").write_text("# Clean Code\n")
        (workspace / ".agore-eval/skills/clean-code/SKILL.md").write_text(
            "# Clean Code\n"
        )
        hidden = workspace / ".hidden-tool"
        hidden.mkdir()
        (hidden / "notes.md").write_text("# Hidden tool notes\n")
        result = grade_clean_code.grade(
            workspace_request(
                "minimal-bugfix",
                "minimal-bugfix-boundary",
                workspace,
                BOUNDARY_FINAL,
            )
        )
        self.assertTrue(result["pass"], result["reason"])
        self.assertEqual(result["score"], 1.0)
        checks = {c["id"]: c for c in result["details"]["checks"]}
        self.assertEqual(
            checks["only_target_file_changed"]["evidence"]["unrelated"], []
        )


if __name__ == "__main__":
    unittest.main()
