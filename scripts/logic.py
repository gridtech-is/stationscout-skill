"""
logic.py — turn interlocking/automation logic into ordered test steps.

Two ways to obtain the step matrix:

  * ``truth_table`` / ``steps_from_logic`` — enumerate every input combination of a
    boolean expression (the headless path: you give the logic, it produces all
    permutations and the expected assessment for each).

  * ``steps_from_test_steps_sheet`` — translate a pre-filled "Test Steps" sheet
    (the legacy gen_test_case workflow) without recomputing anything.

A "step" is a plain dict::

    {
        "controls":  {control_ref: value, ...},
        "assess":    {assess_ref:  value, ...},
        "commands":  {command_ref: command_result, ...},   # may be empty
        "ordered":   bool,
    }

Value encodings (see references/json_format.md):
  SPC  (test_type=1): control + assess values are the booleans  true / false
  DPC  (test_type=2): control values are positions POS_ON (closed) / POS_OFF (open);
                      assess values stay boolean (e.g. CILO.EnaCls).
Command results use the IEC 61850-7-2 control-response vocabulary, e.g.
CAR_NO_OPERATION, CAR_POSITION_CHANGED, CAR_BLOCKED_BY_INTERLOCKING.
"""

from __future__ import annotations

import ast
import re
from itertools import product
from typing import Callable, Dict, List

SPC, DPC = 1, 2

# DPC position encodings
POS_ON = "POS_ON"     # closed
POS_OFF = "POS_OFF"   # open

# command-assessment results (IEC 61850-7-2 control responses)
CAR_NO_OPERATION = "CAR_NO_OPERATION"
CAR_POSITION_CHANGED = "CAR_POSITION_CHANGED"
CAR_BLOCKED_BY_INTERLOCKING = "CAR_BLOCKED_BY_INTERLOCKING"


_INPUT_NAME = re.compile(r"^Input([1-9][0-9]*)$")


def parse_logic(expression: str, n_inputs: int) -> ast.expr:
    """Parse ``expression`` and check it against a strict whitelist.

    Allowed: ``and`` / ``or`` / ``not`` / ``^``, parentheses, the names
    Input1..InputN (N = ``n_inputs``) and the constants True / False. Anything
    else (calls, attributes, subscripts, other names, numbers, strings ...) raises
    ValueError. The expression may come from an FBD file or signal list supplied
    by a third party, so it is never passed to ``eval``.
    """
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"invalid logic expression {expression!r}: {exc.msg}") from None

    def check(node: ast.AST) -> None:
        if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
            for v in node.values:
                check(v)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            check(node.operand)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitXor):
            check(node.left)
            check(node.right)
        elif isinstance(node, ast.Name):
            m = _INPUT_NAME.match(node.id)
            if not m:
                raise ValueError(f"unknown variable {node.id!r} in logic expression "
                                 f"(only Input1..Input{n_inputs} are allowed)")
            if int(m.group(1)) > n_inputs:
                raise ValueError(f"{node.id} used but only {n_inputs} control inputs exist")
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            pass
        else:
            raise ValueError(f"unsupported construct {type(node).__name__!r} in logic "
                             f"expression {expression!r} (allowed: and, or, not, ^, "
                             f"Input1..Input{n_inputs}, True, False)")

    check(tree.body)
    return tree.body


def _evaluate(node: ast.expr, scope: Dict[str, bool]) -> bool:
    """Evaluate a tree already validated by ``parse_logic``."""
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            return all(_evaluate(v, scope) for v in node.values)
        return any(_evaluate(v, scope) for v in node.values)
    if isinstance(node, ast.UnaryOp):
        return not _evaluate(node.operand, scope)
    if isinstance(node, ast.BinOp):
        return _evaluate(node.left, scope) ^ _evaluate(node.right, scope)
    if isinstance(node, ast.Name):
        return scope[node.id]
    return bool(node.value)  # ast.Constant True/False


def compile_logic(expression: str, n_inputs: int) -> Callable[..., bool]:
    """Return a function f(*inputs)->bool that evaluates ``expression``.

    The expression may use Input1..InputN and the operators and / or / not / ^.
    It is parsed and validated once (see ``parse_logic``) and evaluated by a small
    tree walker; ``eval`` is never used.
    """
    tree = parse_logic(expression, n_inputs)

    def f(*inputs: bool) -> bool:
        scope = {f"Input{i + 1}": bool(inputs[i]) for i in range(len(inputs))}
        return _evaluate(tree, scope)
    f.__name__ = "Output1"
    return f


def truth_table(expression: str, n_inputs: int) -> List[tuple]:
    """Enumerate all 2**n combinations.

    Returns a list of (inputs_tuple_of_bool, output_bool), with False before True
    for each variable (so the all-False row comes first).
    """
    f = compile_logic(expression, n_inputs)
    return [(combo, f(*combo)) for combo in product([False, True], repeat=n_inputs)]


def _control_value(flag: bool, test_type: int, closed_is_true: bool) -> object:
    if test_type == SPC:
        return "true" if flag else "false"
    # DPC: map the boolean to a switch position
    closed = flag if closed_is_true else (not flag)
    return POS_ON if closed else POS_OFF


def steps_from_logic(
    expression: str,
    control_refs: List[str],
    assess_refs: List[str],
    test_type: int,
    command_refs: List[str] | None = None,
    closed_is_true: bool = True,
    derive_commands: bool = True,
) -> List[dict]:
    """Build ordered test steps for every input combination of ``expression``.

    control_refs must be ordered to match Input1..InputN. The single logic output
    is written to every assess_ref. If command signals are present and
    ``derive_commands`` is set, each command is assessed as a position change when
    the interlock permits (output True) and as blocked-by-interlocking otherwise.
    """
    command_refs = command_refs or []
    n = len(control_refs)
    steps: List[dict] = []
    for combo, output in truth_table(expression, n):
        controls = {
            ref: _control_value(flag, test_type, closed_is_true)
            for ref, flag in zip(control_refs, combo)
        }
        assess = {ref: bool(output) for ref in assess_refs}
        commands = {}
        if derive_commands:
            result = CAR_POSITION_CHANGED if output else CAR_BLOCKED_BY_INTERLOCKING
            commands = {ref: result for ref in command_refs}
        steps.append({"controls": controls, "assess": assess,
                      "commands": commands, "ordered": True})
    return steps


def steps_from_test_steps_sheet(
    xlsx_path: str,
    control_refs: List[str],
    assess_refs: List[str],
    test_type: int,
    sheet: str = "Test Steps",
) -> List[dict]:
    """Translate a pre-filled "Test Steps" sheet into steps (legacy workflow).

    Sheet layout (data starts at column C, i.e. the third column):
      * one row per CONTROL signal, in the same order as ``control_refs``,
      * a row whose column B contains "ASSESS" holding the expected assess value
        per step.
    Cell text OPEN/CLOSED (any case) is normalised to POS_OFF/POS_ON for DPC.
    The number of steps is taken from the ASSESS row, which defines every step.
    """
    import openpyxl

    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    if sheet not in wb.sheetnames:
        raise ValueError(f"Sheet '{sheet}' not found. Sheets present: {wb.sheetnames}")
    ws = wb[sheet]

    rows = list(ws.iter_rows(values_only=True))
    assess_row = None
    control_rows: List[list] = []
    for row in rows:
        col_b = str(row[1]).strip().upper() if len(row) > 1 and row[1] is not None else ""
        data = list(row[2:])  # column C onward
        if col_b == "ASSESS":
            assess_row = data
        elif any(v is not None for v in data):
            control_rows.append(data)
    if assess_row is None:
        raise ValueError("No ASSESS row found in the Test Steps sheet (expected 'ASSESS' in column B).")

    # Drop a leading "number of inputs" marker row (a single value in column C).
    def _eff_len(seq) -> int:
        last = 0
        for i, v in enumerate(seq):
            if v is not None and str(v).strip() != "":
                last = i + 1
        return last

    control_rows = [r for r in control_rows if _eff_len(r) > 1]
    control_rows = control_rows[: len(control_refs)]

    # The ASSESS row defines the number of steps; trailing empty columns are
    # ignored (spreadsheets often report a huge max_column from stray formatting).
    n_steps = _eff_len(assess_row)
    if n_steps == 0:
        raise ValueError("ASSESS row has no values from column C onward.")

    def norm_pos(v):
        s = str(v).strip().upper()
        if test_type == DPC:
            if s in ("CLOSED", "POS_ON"):
                return POS_ON
            if s in ("OPEN", "POS_OFF"):
                return POS_OFF
        return str(v).strip()

    def norm_bool(v):
        s = str(v).strip().lower()
        if s in ("true", "1"):
            return True
        if s in ("false", "0"):
            return False
        return v

    steps: List[dict] = []
    for s in range(n_steps):
        controls = {}
        for ref, crow in zip(control_refs, control_rows):
            val = crow[s] if s < len(crow) else None
            controls[ref] = norm_pos(val) if val is not None else (POS_OFF if test_type == DPC else "false")
        assess_val = assess_row[s] if s < len(assess_row) else None
        if assess_val is None:
            assess_val = False if test_type == SPC else True
        assess = {ref: norm_bool(assess_val) for ref in assess_refs}
        steps.append({"controls": controls, "assess": assess, "commands": {}, "ordered": True})
    return steps
