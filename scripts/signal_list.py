"""
signal_list.py — read the "merkjalisti" (signal list) Excel workbook.

The signal list is the single source of truth for *which* 61850 signals take part
in a test and *what role* each one plays. The library reads the "Signal Addresses"
sheet and returns a structured view the generator can act on without any GUI.

Expected "Signal Addresses" sheet layout (row 1 is a header, data starts row 2):

    A: IED name              e.g. AA1D1Q01Q1
    B: Signal reference      e.g. AA1D1Q01Q1QB1/CILO1.EnaCls
    C: Group type            one of CONTROL | ASSESS | COMMAND
    D: Variable mapping      Input1..InputN (controls), Output1.. (assess), Send1.. (command)

Column D is what ties a CONTROL signal to a logic input: "Input3" means this
signal is the third variable in the boolean logic expression. ASSESS rows map to
the logic outputs, COMMAND rows to command-assessment signals.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List

import openpyxl

CONTROL, ASSESS, COMMAND = "CONTROL", "ASSESS", "COMMAND"


@dataclass
class SignalList:
    """Structured view of a signal list."""
    rows: List[dict] = field(default_factory=list)            # raw rows: ied, ref, group, var
    control: List[str] = field(default_factory=list)          # refs ordered by Input index
    assess: List[str] = field(default_factory=list)           # refs ordered by Output index
    command: List[str] = field(default_factory=list)          # refs ordered by Send index
    dut: str = ""                                             # LN base of the first ASSESS signal
    dut_signal: str = ""                                      # full first ASSESS signal reference

    def group_types(self) -> Dict[str, List[str]]:
        """Return the signalGroups mapping StationScout expects."""
        return {CONTROL: self.control, ASSESS: self.assess, COMMAND: self.command}

    def signal_bases(self) -> List[str]:
        """All signal refs trimmed to their LNode base (for SCD cross-checking)."""
        return [r["ref"].split(".")[0] for r in self.rows]


def _var_index(var: str) -> int:
    """Extract the trailing integer of a mapping label like 'Input12' -> 12."""
    m = re.search(r"(\d+)\s*$", str(var))
    return int(m.group(1)) if m else 0


def read_signal_list(xlsx_path: str, sheet: str = "Signal Addresses") -> SignalList:
    """Read and validate the signal list, returning a SignalList."""
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    if sheet not in wb.sheetnames:
        raise ValueError(f"Sheet '{sheet}' not found. Sheets present: {wb.sheetnames}")
    ws = wb[sheet]

    sl = SignalList()
    typed: Dict[str, List[tuple]] = {CONTROL: [], ASSESS: [], COMMAND: []}

    for r in range(2, ws.max_row + 1):
        ied = ws.cell(r, 1).value
        ref = ws.cell(r, 2).value
        group = ws.cell(r, 3).value
        var = ws.cell(r, 4).value
        if ref is None or group is None:
            continue
        ref = str(ref).strip()
        group = str(group).strip().upper()
        var = "" if var is None else str(var).strip()
        if group not in typed:
            raise ValueError(f"Row {r}: unknown group type '{group}' "
                             f"(expected CONTROL, ASSESS or COMMAND)")
        sl.rows.append({"ied": ied, "ref": ref, "group": group, "var": var})
        typed[group].append((_var_index(var), ref))

    # order each group by its mapping index so Input1, Input2, ... line up with logic
    sl.control = [ref for _i, ref in sorted(typed[CONTROL])]
    sl.assess = [ref for _i, ref in sorted(typed[ASSESS])]
    sl.command = [ref for _i, ref in sorted(typed[COMMAND])]

    if not sl.assess:
        raise ValueError("Signal list has no ASSESS signal — cannot determine the DUT.")
    sl.dut_signal = sl.assess[0]
    sl.dut = sl.dut_signal.split("/")[0]

    if not sl.control:
        raise ValueError("Signal list has no CONTROL signals — nothing to drive the test.")

    return sl
