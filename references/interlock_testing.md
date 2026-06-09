# Interlock testing with StationScout

Concepts behind the generator, distilled from the OMICRON *Interlock Testing*
application note (ANPUC_25004) and the StationScout help. Read this when you need to
reason about *what* a test should contain, not just *how* the JSON is shaped.

## Why interlocking is the canonical logic test

With StationScout the automation logic of an IED is tested by **simulating its
inputs** (switch positions, either from simulated IEDs or real switchgear status)
and **evaluating its outputs**. Interlocking is the most common such scenario, so it
is the worked example — but the same mechanics test any boolean automation logic.

In IEC 61850 the result of an interlocking condition is the **enable status in the
`CILO` logical node**:

- `CILO.EnaCls` — closing is permitted (true) or blocked (false).
- `CILO.EnaOpn` — opening is permitted / blocked.

Because the result is read back from `CILO`, **you do not have to re-implement the
logic equation inside the test set**. You drive all the input combinations and let
StationScout compare the actual `CILO` status to the expected one. (The generator
*can* compute expected values from a logic expression or FBD so the test is fully
specified, but the device's own `CILO` is the reference at run time.)

## Assessment

Assessment is comparison to an expected value, manual or automatic. With
**automated assessment** StationScout, after setting the control values, waits the
*system response time* (`assessmentLockoutTime`) and then checks each ASSESS signal
within the *assessment timeout* (`autoAssessTimeout`). With **automated setting of
control values** it drives the CONTROL (and COMMAND) signals each step — via IEC
61850 control services on real IEDs, or by setting simulated values.

## The three signal roles

A logic test is built from three signal groups (see `signal_list.md`):

1. **Control** — the signals manipulated during the test. For a disconnector
   interlock these are the positions of the surrounding switchgear (`CSWI.Pos`,
   `XSWI.Pos`, `XCBR.Pos`) that feed the interlock condition.
2. **Signal assessment** — the signals read back and compared, i.e. the `CILO`
   enable of the device under test.
3. **Command assessment** — optionally, StationScout sends a real command (e.g. a
   Close to the disconnector's `CSWI.Pos`) and assesses the response. With a
   sufficient timeout this also exercises hard-wired interlock logic. The response
   is checked against the IEC 61850-7-2 control-response set:
   - `CAR_NO_OPERATION`
   - `CAR_POSITION_CHANGED` (the command went through — interlock permitted it)
   - `CAR_BLOCKED_BY_INTERLOCKING` (the command was correctly blocked)

   **Command assessment issues live commands — it is not suggested on energised
   primary systems.**

## From logic diagram to test plan

An interlocking diagram (gates over switch positions) converts into a **condition
matrix**: one column per test step, one row per input switch, plus the expected
`CILO` result. For example, the closing permit of a line disconnector QB1 might
depend on the positions of several disconnectors and a breaker in adjacent bays;
each combination of those positions is a step, and the expected `EnaCls` is the
logic output for that combination.

Doing this by hand is tedious and error-prone, which is exactly what this skill
automates: enumerate every input combination, evaluate the logic (from a boolean
expression or a derived FBD), and emit the assessed steps.

## Practical guidance

- **Scope a test to one DUT / one interlock.** The number of steps is `2^n` in the
  number of control inputs — 6 inputs is 64 steps, 10 is 1024. Include only the
  inputs that actually feed the condition under test.
- **EnaCls vs EnaOpn.** Pick the enable that matches the operation you are
  verifying (closing vs opening); they are separate conditions.
- **Polarity.** Decide what a logic `True` input means (closed vs open) and keep it
  consistent. The generator defaults to `True == CLOSED (POS_ON)`; use
  `--open-is-true` to invert.
- **Timers.** Increase `assessmentLockoutTime` when a step needs a visual check or
  when assessing slower hard-wired logic.
- **Trust the SCD.** Build references from the SCD's `LNode` list so they match the
  engineered configuration exactly. For deeper SCL work (tracing GOOSE/SV, building
  signal lists from the SCD), use the `iec-61850-scl` skill alongside this one.
