#!/usr/bin/env python3
"""
generate.py — headless CLI: signal list (+ SCD + logic) -> StationScout test-case JSON.

This is the one-shot entry point. It glues the modules together with no GUI:

    read signal list  ->  resolve DUT + parent IED from the SCD  ->  build steps
    (from a logic expression, an IEC 61131-3 FBD file, or a pre-filled Test Steps
    sheet)  ->  assemble JSON  ->  validate  ->  write.

Examples
--------
From a boolean logic expression (recommended, fully headless):

    python generate.py \
        --signal-list signal_list.xlsx \
        --scd station.scd \
        --logic "Input1 and Input2 and (not Input3)" \
        --test-type DPC \
        --name "Interlocking QB1 Close" \
        --out QB1_close.json

From a pre-filled Test Steps sheet (legacy gen_test_case workflow):

    python generate.py --signal-list signal_list.xlsx --scd station.scd \
        --from-test-steps --test-type DPC --name "QB1" --out qb1.json

From an IEC 61131-3 FBD file (logic is derived automatically):

    python generate.py --signal-list signal_list.xlsx --scd station.scd \
        --fbd interlocking_FBD_61131-3.xml --test-type DPC --name "QB1" --out qb1.json
"""

from __future__ import annotations

import argparse
import os
import sys

# Allow running from any working directory: ensure sibling modules import cleanly.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import scl
import signal_list as sl_mod
import logic as logic_mod
import testcase as tc_mod

TEST_TYPES = {"SPC": logic_mod.SPC, "DPC": logic_mod.DPC, "1": logic_mod.SPC, "2": logic_mod.DPC}


def build(args) -> dict:
    signal_list = sl_mod.read_signal_list(args.signal_list)
    test_type = TEST_TYPES[str(args.test_type).upper()]

    # Resolve DUT + owning IED against the SCD, and cross-check every signal exists.
    root = scl.get_root(args.scd)
    ns = scl.get_namespaces(args.scd)
    ieds = scl.list_ieds(root, ns)
    scd_addrs = scl.list_lnode_addresses(root, ns)
    parent = scl.resolve_parent_ied(ieds, signal_list.dut)
    if parent is None:
        raise SystemExit(f"ERROR: no IED in the SCD owns DUT '{signal_list.dut}'. IEDs: {ieds}")
    missing = scl.verify_addresses_in_scd(signal_list.signal_bases(), scd_addrs)
    if missing and not args.allow_missing:
        raise SystemExit("ERROR: signal references not found in the SCD:\n  " +
                         "\n  ".join(missing) +
                         "\n(use --allow-missing to override)")

    # Decide where the steps come from.
    logic_expr = args.logic
    if args.fbd:
        pous = scl.parse_fbd(args.fbd)
        if not pous or not pous[0]["expressions"]:
            raise SystemExit(f"ERROR: no logic derived from FBD file {args.fbd}")
        logic_expr = pous[0]["expressions"][0]
        print(f"Derived logic from FBD ({pous[0]['pou']}): {logic_expr}")

    if args.from_test_steps:
        steps = logic_mod.steps_from_test_steps_sheet(
            args.signal_list, signal_list.control, signal_list.assess, test_type)
    elif logic_expr:
        steps = logic_mod.steps_from_logic(
            expression=logic_expr,
            control_refs=signal_list.control,
            assess_refs=signal_list.assess,
            test_type=test_type,
            command_refs=signal_list.command,
            closed_is_true=not args.open_is_true,
            derive_commands=not args.no_commands,
        )
    else:
        raise SystemExit("ERROR: provide one of --logic, --fbd or --from-test-steps.")

    obj = tc_mod.build_test_case(
        test_name=args.name,
        parent_ied=parent,
        group_types=signal_list.group_types(),
        steps=steps,
        assessment_lockout_time=args.lockout,
        auto_assess_timeout=args.timeout,
        switch_operation_time=args.switch_time,
    )
    tc_mod.validate_test_case(obj)
    return obj


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Generate a StationScout test-case JSON (headless).")
    p.add_argument("--signal-list", required=True, help="Path to the signal-list .xlsx")
    p.add_argument("--scd", required=True, help="Path to the .scd / SCL file")
    p.add_argument("--name", required=True, help="Test-case name (shown in StationScout)")
    p.add_argument("--out", required=True, help="Output .json path")
    p.add_argument("--test-type", default="DPC", help="DPC (switchgear OPEN/CLOSED) or SPC (true/false)")

    src = p.add_argument_group("logic source (choose one)")
    src.add_argument("--logic", help="Boolean expression over Input1..InputN")
    src.add_argument("--fbd", help="IEC 61131-3 PLCOpen FBD/XML file to derive the logic from")
    src.add_argument("--from-test-steps", action="store_true",
                     help="Read a pre-filled 'Test Steps' sheet instead of computing permutations")

    p.add_argument("--open-is-true", action="store_true",
                   help="DPC polarity: treat a True input as OPEN (default: True == CLOSED)")
    p.add_argument("--no-commands", action="store_true",
                   help="Do not derive command-assessment results from the logic output")
    p.add_argument("--allow-missing", action="store_true",
                   help="Proceed even if some signal refs are absent from the SCD")
    p.add_argument("--lockout", type=float, default=1.5, help="assessmentLockoutTime (s)")
    p.add_argument("--timeout", type=float, default=1.5, help="autoAssessTimeout (s)")
    p.add_argument("--switch-time", type=float, default=1.5, help="switchOperationTime (s)")

    args = p.parse_args(argv)
    try:
        obj = build(args)
    except ValueError as exc:  # rejected logic expression / FBD content
        raise SystemExit(f"ERROR: {exc}")
    out = tc_mod.write_test_case(obj, args.out)
    tc = obj["testCases"][0]
    groups = ", ".join("{}={}".format(g["groupType"], len(g["signalRefs"])) for g in tc["signalGroups"])
    print("OK: wrote " + out)
    print("    parent IED : " + tc["parent"])
    print("    signalGroups: " + groups)
    print("    testSteps  : " + str(len(tc["testSteps"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
