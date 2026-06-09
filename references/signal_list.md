# The signal list (merkjalisti)

The signal list is the Excel workbook that defines a StationScout logic test. It is
the **single source of truth**: which 61850 signals take part, what role each plays,
and how each control maps to a logic variable. `signal_list.py` reads it; nothing is
hard-coded in the scripts.

## "Signal Addresses" sheet

Row 1 is a header. Data starts on row 2. Four columns:

| Col | Name              | Example                          | Purpose |
|-----|-------------------|----------------------------------|---------|
| A   | IED name          | `AA1D1Q01Q1`                     | Owning IED (informational; the parent is resolved from the SCD). |
| B   | Signal reference  | `AA1D1Q01Q1QB1/CILO1.EnaCls`     | Full IEC 61850 reference. |
| C   | Group type        | `CONTROL` / `ASSESS` / `COMMAND` | The signal's role. |
| D   | Variable mapping  | `Input1`, `Output1`, `Send1`     | Ties the row to a logic variable. |

Example:

```
IED name     | Signal Address                     | Group   | Map
AA1D1Q01Q1   | AA1D1Q01Q1QB1/CILO1.EnaCls         | ASSESS  | Output1
AA1D1Q01Q1   | AA1D1Q01Q1QA1/CSWI1.Pos            | CONTROL | Input1
AA1D1Q01Q1   | AA1D1Q01Q1QB2/CSWI1.Pos            | CONTROL | Input2
AA1D1Q05Q1   | AA1D1Q05Q1CBSW/XCBR1.Pos.stVal     | CONTROL | Input3
AA1D1Q05Q1   | AA1D1Q05Q1CBSW/XSWI1.Pos.stVal     | CONTROL | Input4
AA1D1Q05Q1   | AA1D1Q05Q1CBSW/XSWI2.Pos.stVal     | CONTROL | Input5
AA1D1Q05Q1   | AA1D1Q05Q1CBSW/XSWI3.Pos.stVal     | CONTROL | Input6
AA1D1Q01Q1   | AA1D1Q01Q1QB1/CSWI1.Pos            | COMMAND | Send1
```

### Roles

- **CONTROL** — signals manipulated during the test (the switch positions feeding
  the interlock). Ordered by the `Input` index, so `Input1` is the first variable in
  the logic expression, `Input2` the second, and so on. This ordering is how a
  boolean expression or an FBD's inputs line up with the right signals.
- **ASSESS** — signals StationScout reads back and compares to an expected value.
  For interlocking this is the `CILO` enable (`EnaCls` for closing, `EnaOpn` for
  opening). **The first ASSESS signal identifies the DUT** — its LN base
  (everything before the `/`) is the device under test, and the owning IED becomes
  the test case `parent`.
- **COMMAND** — signals StationScout actively commands and whose response it
  assesses (e.g. send a Close to `CSWI.Pos` and check for blocked-by-interlocking).
  Optional. Never use command assessment on a live primary system.

## Address rules

A signal reference is an `LNode` **base** plus a **data path**:

```
<iedName><ldInst>/<prefix><lnClass><lnInst> . <data path>
└──────────── base (must exist in the SCD) ───────────┘   └── e.g. .EnaCls / .Pos / .Pos.stVal
```

Example: `AA1D1Q05Q1CBSW/XSWI1.Pos.stVal`
- base `AA1D1Q05Q1CBSW/XSWI1` → IED `AA1D1Q05Q1`, LD `CBSW`, LN `XSWI1`
- data path `.Pos.stVal`

The generator trims each reference to its base and checks it against the SCD's
`LNode` list. Anything missing is reported (and stops generation unless
`--allow-missing`), which catches typos before they reach StationScout.

Common logical nodes in interlock tests:

| LN     | Meaning                         | Typical data path |
|--------|---------------------------------|-------------------|
| `CILO` | Interlocking (enable status)    | `.EnaCls`, `.EnaOpn` |
| `CSWI` | Switch controller (controllable position) | `.Pos` |
| `XCBR` | Circuit breaker                 | `.Pos.stVal` |
| `XSWI` | Switch/disconnector             | `.Pos.stVal` |

## "Test Steps" sheet (legacy / optional)

Only used by `--from-test-steps`. Data starts at column C. One row per CONTROL
signal (same order as the CONTROL rows above), holding `OPEN`/`CLOSED` (DPC) or
`true`/`false` (SPC) per step; plus one row whose **column B reads `ASSESS`** with
the expected assess value per step. `OPEN`/`CLOSED` are normalised to
`POS_OFF`/`POS_ON`. With a boolean expression or an FBD you do not need this sheet —
the steps are computed.
