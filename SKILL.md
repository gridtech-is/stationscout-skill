---
name: stationscout
description: >-
  Generate, understand and validate OMICRON StationScout test cases for IEC 61850
  digital substations — especially interlocking (CILO) logic tests and other
  automation-logic tests — from a signal list (merkjalisti), an SCD/SCL file, and
  either a boolean logic expression or an IEC 61131-3 (PLCOpen) FBD file. Use this
  skill whenever the user mentions StationScout, interlock testing, interlocking,
  CILO, EnaCls/EnaOpn, logic testing of an IED, a "merkjalisti" / signal list for a
  substation test, generating test steps or test permutations, a StationScout JSON
  import file, or wants Python to build switchgear (DPC OPEN/CLOSED) or single-point
  (SPC true/false) test cases — even if they don't name StationScout explicitly.
---

# StationScout test-case generator

This skill builds **StationScout-importable JSON test cases** for IEC 61850 logic
testing without any GUI. It is the headless, scriptable companion to the
`gen_test_case` workflow: give it a signal list, an SCD file, and the logic under
test, and it produces every test-step permutation, fully assessed, validated
against the StationScout import schema (verified with StationScout 3.00).

The classic use is **interlock testing**: a disconnector or breaker has an
interlocking condition expressed in its `CILO` logical node (`EnaCls` / `EnaOpn`).
You drive the positions of the surrounding switchgear (`CSWI.Pos`, `XSWI.Pos`,
`XCBR.Pos`) and StationScout reads back whether closing/opening is enabled. The
same machinery tests any boolean automation logic.

## When to reach for which input

There are three ways to supply the logic. Pick based on what the user has:

1. **Boolean expression** (the cleanest, fully headless path) — the user can state
   the interlock condition as `Input1 and (Input2 or (Input3 and Input4 and Input5)) and Input6`.
   The generator enumerates all `2^n` combinations and assesses each.
2. **IEC 61131-3 FBD file** (PLCOpen `.xml`) — the engineering logic already exists
   as a function-block diagram. The generator derives the boolean expression from it
   automatically (`--fbd`), so nothing is transcribed by hand. For deeper SCL/FBD
   questions, also consider the `iec-61850-scl` skill.
3. **Pre-filled "Test Steps" sheet** — the legacy `gen_test_case` workflow where a
   human already laid out the position matrix in Excel. The generator just
   translates it (`--from-test-steps`).

## The workflow

1. **Read the signal list** (`signal_list.py`). It is the source of truth for which
   61850 signals take part and what role each plays. See
   `references/signal_list.md` for the exact sheet layout. In short, the
   "Signal Addresses" sheet has columns: IED name, signal reference, group type
   (`CONTROL` / `ASSESS` / `COMMAND`), and a mapping label (`Input1..N`, `Output1`,
   `Send1`). The first `ASSESS` signal identifies the device under test (DUT).

2. **Resolve the DUT and parent IED against the SCD** (`scl.py`). The DUT is the
   LN base of the assessed signal (e.g. `AA1D1Q01Q1QB1`); its owning IED (e.g.
   `AA1D1Q01Q1`) becomes the test case's `parent`. Every signal reference is
   cross-checked against the SCD's `LNode` list so typos surface before import.

3. **Build the steps** (`logic.py`) from the chosen logic source.

4. **Assemble + validate the JSON** (`testcase.py`) against the schema and write it.

The one-shot CLI `scripts/generate.py` does all four. Read
`references/json_format.md` before hand-editing any output, and
`references/interlock_testing.md` for the CILO / command-assessment concepts.

## Quick start

Run from `scripts/` (or anywhere — the CLI puts its own directory on the path).
Requires `openpyxl` and, ideally, `jsonschema` (a structural fallback runs without it).

From a boolean expression (recommended):

```bash
python generate.py \
  --signal-list path/to/merkjalisti.xlsx \
  --scd path/to/station.scd \
  --logic "Input1 and Input2 and (not Input3)" \
  --test-type DPC \
  --name "Interlocking QB1 Close" \
  --out QB1_close.json
```

From an IEC 61131-3 FBD file (logic derived automatically):

```bash
python generate.py --signal-list merkjalisti.xlsx --scd station.scd \
  --fbd interlocking_FBD_61131-3.xml --test-type DPC --name "QB1" --out qb1.json
```

From a pre-filled Test Steps sheet (legacy workflow):

```bash
python generate.py --signal-list merkjalisti.xlsx --scd station.scd \
  --from-test-steps --test-type DPC --name "QB1" --out qb1.json
```

A worked end-to-end example (signal list + SCD + FBD) lives in `examples/`.

## Test types and value encodings

Get these right — StationScout rejects mismatched value vocabularies.

- **DPC** (`--test-type DPC`, switchgear OPEN/CLOSED): `CONTROL` values are switch
  positions `POS_ON` (closed) / `POS_OFF` (open); `ASSESS` values stay boolean (the
  CILO enable, `true` / `false`). Default polarity treats a `True` logic input as
  CLOSED (`POS_ON`); flip it with `--open-is-true` if your inputs read the other way.
- **SPC** (`--test-type SPC`, single-point true/false): `CONTROL` and `ASSESS`
  values are the booleans `true` / `false`.
- **COMMAND** signals (optional): assessed with IEC 61850-7-2 control responses —
  `CAR_NO_OPERATION`, `CAR_POSITION_CHANGED`, `CAR_BLOCKED_BY_INTERLOCKING`. For a
  logic-derived run the command is assessed as a position change when the interlock
  permits the operation and blocked-by-interlocking otherwise. Command assessment
  sends real commands — never enable it on a live primary system.

## Files in this skill

```
stationscout/
├── SKILL.md
├── scripts/
│   ├── generate.py       # one-shot CLI (start here)
│   ├── signal_list.py    # read the merkjalisti (Signal Addresses sheet)
│   ├── scl.py            # parse SCD (IEDs/LNodes, DUT) + IEC 61131-3 FBD
│   ├── logic.py          # truth tables + step matrices
│   └── testcase.py       # JSON schema, assembly, validation, writing
├── references/
│   ├── json_format.md        # field-by-field StationScout JSON spec
│   ├── interlock_testing.md  # CILO, signal groups, command assessment
│   └── signal_list.md        # the signal-list Excel layout + address rules
└── examples/             # runnable sample: signal list, SCD, FBD
```

## Notes and pitfalls

- **Permutations explode.** `n` control inputs give `2^n` steps; 6 inputs is 64, 10
  is 1024. Keep test cases to one interlock/DUT and the inputs that actually feed it.
- **Address strings must match the SCD exactly.** A signal reference is an `LNode`
  base (`<iedName><ldInst>/<prefix><lnClass><lnInst>`) plus a data path
  (`.EnaCls`, `.Pos`, `.Pos.stVal`). The generator stops on any reference missing
  from the SCD; `--allow-missing` overrides this only when you know why.
- **The signal list, not the code, decides roles.** To add or remove a signal,
  edit the "Signal Addresses" sheet — never hard-code references in scripts.
