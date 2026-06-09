# Example: QB1 line-disconnector interlock (bay Q04/Q01)

A complete, runnable interlock test based on the OMICRON *Interlock Testing*
application note and the `gen_test_case` sample data.

| File | Role |
|------|------|
| `signal_list_example.xlsx` | The signal list (merkjalisti). "Signal Addresses" sheet defines CONTROL/ASSESS/COMMAND signals; "Test Steps" holds a pre-filled position matrix. |
| `station_example.scd` | The substation SCL; used to resolve the DUT's parent IED and verify every signal reference. |
| `interlocking_FBD_61131-3.xml` | The interlocking logic as an IEC 61131-3 PLCOpen FBD. |
| `QB1_example_output.json` | A generated, schema-valid StationScout test case (64 steps). |

Regenerate the output from the FBD logic:

```bash
cd ..
python scripts/generate.py \
  --signal-list examples/signal_list_example.xlsx \
  --scd examples/station_example.scd \
  --fbd examples/interlocking_FBD_61131-3.xml \
  --test-type DPC --name "Interlocking QB1 Close" \
  --out examples/QB1_example_output.json --allow-missing
```

The DUT (`AA1D1Q01Q1QB1`) resolves to parent IED `AA1D1Q01Q1`. The FBD yields
`Input1 and (Input2 or (Input3 and Input4 and Input5)) and Input6`, which the
generator expands into all 2^6 = 64 position combinations with the expected
`CILO.EnaCls` assessment and command result per step.
