# StationScout test-case JSON format

This is the import format StationScout's **Logic Testing** feature reads (verified
with StationScout 3.00). One file can carry several test cases. `testcase.py` builds
and validates exactly this shape.

## Top level

```json
{
  "version": "1.2",
  "testCases": [ { ... } ]
}
```

| Field       | Type   | Notes                                        |
|-------------|--------|----------------------------------------------|
| `version`   | string | Format version, written as a string (e.g. "1.2"). |
| `testCases` | array  | One object per test case (required, non-empty). |

## A test case

```json
{
  "name": "Interlocking QB1 Close",
  "parent": "AA1D1Q01Q1",
  "autoSetControlValues": true,
  "autoAssess": true,
  "assessmentLockoutTime": 1.5,
  "autoAssessTimeout": 1.5,
  "switchOperationTime": 1.5,
  "signalGroups": [ ... ],
  "testSteps": [ ... ]
}
```

| Field                   | Type    | Meaning |
|-------------------------|---------|---------|
| `name`                  | string  | Shown in StationScout. |
| `parent`                | string  | The IED that owns the DUT — the test attaches here. |
| `autoSetControlValues`  | boolean | StationScout sets the CONTROL/COMMAND signals each step. Requires control values defined per step. |
| `autoAssess`            | boolean | StationScout evaluates ASSESS signals each step. Requires expected values per step. |
| `assessmentLockoutTime` | number  | Seconds; system response time — pause after setting controls before assessing. |
| `autoAssessTimeout`     | number  | Seconds; how long to wait for the assessed value. |
| `switchOperationTime`   | number  | Seconds; allowance for a switch to physically operate. |
| `signalGroups`          | array   | The signals in the test, grouped by role. |
| `testSteps`             | array   | The ordered steps. |

All of the above are required by the schema.

## Signal groups

Each group lists the signal references that play one role.

```json
"signalGroups": [
  { "groupType": "CONTROL", "signalRefs": [
      "AA1D1Q01Q1QA1/CSWI1.Pos",
      "AA1D1Q05Q1CBSW/XCBR1.Pos.stVal"
  ] },
  { "groupType": "ASSESS",  "signalRefs": [ "AA1D1Q01Q1QB1/CILO1.EnaCls" ] },
  { "groupType": "COMMAND", "signalRefs": [ "AA1D1Q01Q1QB1/CSWI1.Pos" ] }
]
```

`groupType` is one of `CONTROL`, `ASSESS`, `COMMAND`. `signalRefs` are full IEC
61850 references (see `signal_list.md` for how they are formed). Empty groups are
omitted.

## Test steps

Each step pairs every participating signal with its expected value for that step.

```json
{
  "description": "",
  "ordered": true,
  "expected": [
    { "signalRef": "AA1D1Q01Q1QA1/CSWI1.Pos",        "value": "POS_OFF" },
    { "signalRef": "AA1D1Q05Q1CBSW/XCBR1.Pos.stVal", "value": "POS_ON"  },
    { "signalRef": "AA1D1Q01Q1QB1/CILO1.EnaCls",     "value": false      },
    { "signalRef": "AA1D1Q01Q1QB1/CSWI1.Pos",        "commandResult": "CAR_BLOCKED_BY_INTERLOCKING" }
  ]
}
```

| Field         | Type    | Notes |
|---------------|---------|-------|
| `description` | string  | Optional free text. |
| `ordered`     | boolean | Whether the signal operations in this step must be applied in order (required). |
| `expected`    | array   | One entry per signal (required). |

Each `expected` entry has a `signalRef` and **exactly one** of:

- `value` — a string or boolean. CONTROL/ASSESS use this.
  - DPC positions: `"POS_ON"` (closed) / `"POS_OFF"` (open).
  - SPC / boolean assess: `true` / `false`.
- `commandResult` — a string from the IEC 61850-7-2 control-response set, used for
  COMMAND signals: `"CAR_NO_OPERATION"`, `"CAR_POSITION_CHANGED"`,
  `"CAR_BLOCKED_BY_INTERLOCKING"`.

The schema enforces the one-of: an entry with neither, or both, is invalid.

## Validation

`testcase.validate_test_case(obj)` checks the object against the Draft 2020-12
schema embedded in `testcase.py` (it uses `jsonschema` when installed, and a
lightweight structural check otherwise). Always validate before importing — a
schema-valid file is what StationScout will accept.
