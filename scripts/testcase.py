"""
testcase.py — assemble and validate a StationScout-importable test-case JSON.

The output object matches what StationScout's "Logic Testing" feature imports
(verified against StationScout 3.00 and the OMICRON Interlock Testing app note).
See references/json_format.md for the field-by-field specification.
"""

from __future__ import annotations

import json
from typing import Dict, List

# --------------------------------------------------------------------------- #
# JSON schema (Draft 2020-12) — the contract StationScout import expects.
# --------------------------------------------------------------------------- #
TEST_CASE_SCHEMA = {
    "$schema": "http://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {
        "version": {"type": "string"},
        "testCases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "parent": {"type": "string"},
                    "autoSetControlValues": {"type": "boolean"},
                    "autoAssess": {"type": "boolean"},
                    "assessmentLockoutTime": {"type": "number"},
                    "autoAssessTimeout": {"type": "number"},
                    "switchOperationTime": {"type": "number"},
                    "signalGroups": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "groupType": {"type": "string",
                                              "enum": ["CONTROL", "ASSESS", "COMMAND"]},
                                "signalRefs": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["groupType", "signalRefs"],
                        },
                    },
                    "testSteps": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "description": {"type": "string"},
                                "ordered": {"type": "boolean"},
                                "expected": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "signalRef": {"type": "string"},
                                            "value": {"type": ["string", "boolean"]},
                                            "commandResult": {"type": "string"},
                                        },
                                        "required": ["signalRef"],
                                        "oneOf": [
                                            {"required": ["value"]},
                                            {"required": ["commandResult"]},
                                        ],
                                    },
                                },
                            },
                            "required": ["ordered", "expected"],
                        },
                    },
                },
                "required": [
                    "name", "parent", "autoSetControlValues", "autoAssess",
                    "assessmentLockoutTime", "autoAssessTimeout",
                    "switchOperationTime", "signalGroups", "testSteps",
                ],
            },
        },
    },
    "required": ["version", "testCases"],
}


def build_test_case(
    test_name: str,
    parent_ied: str,
    group_types: Dict[str, List[str]],
    steps: List[dict],
    version: str = "1.2",
    auto_set_control_values: bool = True,
    auto_assess: bool = True,
    assessment_lockout_time: float = 1.5,
    auto_assess_timeout: float = 1.5,
    switch_operation_time: float = 1.5,
) -> dict:
    """Assemble the full test-case object from signal groups and ordered steps."""
    signal_groups = [
        {"groupType": gtype, "signalRefs": refs}
        for gtype, refs in group_types.items() if refs
    ]

    test_steps = []
    for step in steps:
        expected = []
        for ref, val in step.get("controls", {}).items():
            expected.append({"signalRef": ref, "value": val})
        for ref, val in step.get("assess", {}).items():
            expected.append({"signalRef": ref, "value": val})
        for ref, result in step.get("commands", {}).items():
            expected.append({"signalRef": ref, "commandResult": result})
        test_steps.append({
            "description": step.get("description", ""),
            "ordered": bool(step.get("ordered", True)),
            "expected": expected,
        })

    return {
        "version": str(version),
        "testCases": [{
            "name": test_name,
            "parent": parent_ied,
            "autoSetControlValues": auto_set_control_values,
            "autoAssess": auto_assess,
            "assessmentLockoutTime": assessment_lockout_time,
            "autoAssessTimeout": auto_assess_timeout,
            "switchOperationTime": switch_operation_time,
            "signalGroups": signal_groups,
            "testSteps": test_steps,
        }],
    }


def validate_test_case(obj: dict) -> None:
    """Validate ``obj`` against TEST_CASE_SCHEMA. Raises on failure.

    Uses jsonschema if available; otherwise runs a light structural fallback so
    the library still works in minimal environments.
    """
    try:
        import jsonschema
        jsonschema.validate(obj, TEST_CASE_SCHEMA)
        return
    except ImportError:
        pass

    assert isinstance(obj.get("version"), str), "version must be a string"
    cases = obj.get("testCases")
    assert isinstance(cases, list) and cases, "testCases must be a non-empty array"
    for tc in cases:
        for key in ("name", "parent", "signalGroups", "testSteps"):
            assert key in tc, f"test case missing '{key}'"
        for g in tc["signalGroups"]:
            assert g["groupType"] in ("CONTROL", "ASSESS", "COMMAND")
        for st in tc["testSteps"]:
            assert "ordered" in st and "expected" in st
            for e in st["expected"]:
                assert "signalRef" in e
                assert ("value" in e) ^ ("commandResult" in e), \
                    "each expected entry needs exactly one of value / commandResult"


def write_test_case(obj: dict, out_path: str) -> str:
    """Write the JSON to disk (pretty-printed) and return the path."""
    if not out_path.lower().endswith(".json"):
        out_path += ".json"
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2)
    return out_path
