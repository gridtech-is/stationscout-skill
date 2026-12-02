"""
scl.py — IEC 61850 SCL (SCD/SCD-like) parsing helpers for StationScout test generation.

Two jobs:
  1. Parse an SCD file to enumerate IEDs and build the canonical LNode signal
     addresses StationScout uses (iedName + ldInst + "/" + prefix + lnClass + lnInst).
  2. Parse an IEC 61131-3 (PLCOpen) FBD/XML file into a boolean expression plus the
     61850 addresses of its input/output variables, so interlocking logic does not
     have to be transcribed by hand.

No GUI, no side effects on import. Everything is a plain function.
"""

from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from typing import Dict, List, Tuple


# --------------------------------------------------------------------------- #
# SCD parsing
# --------------------------------------------------------------------------- #
def get_namespaces(scd_path: str) -> Dict[str, str]:
    """Return a namespace map with the default SCL namespace bound to the 'scl' prefix.

    ElementTree cannot query a default (unprefixed) namespace, so we re-bind the
    first declared namespace to an explicit 'scl' prefix that the find/findall
    calls below rely on.
    """
    namespaces: Dict[str, str] = {}
    for _event, (prefix, uri) in ET.iterparse(scd_path, events=("start-ns",)):
        namespaces.setdefault(prefix, uri)
    if not namespaces:
        return {}
    first_prefix = next(iter(namespaces))
    out = {"scl": namespaces.pop(first_prefix)}
    out.update(namespaces)
    return out


def get_root(scd_path: str) -> ET.Element:
    """Parse the SCD and return the root element (raises on missing/invalid file)."""
    if not os.path.isfile(scd_path):
        raise FileNotFoundError(f"SCD file not found: {scd_path}")
    return ET.parse(scd_path).getroot()


def list_ieds(root: ET.Element, namespaces: Dict[str, str]) -> List[str]:
    """Return the names of every <IED> in the SCD."""
    return [ied.get("name") for ied in root.findall(".//scl:IED", namespaces) if ied.get("name")]


def list_lnode_addresses(root: ET.Element, namespaces: Dict[str, str]) -> List[str]:
    """Build the StationScout-style LNode addresses from every <LNode> in the SCD.

    Address form: ``<iedName><ldInst>/<prefix><lnClass><lnInst>`` — e.g.
    ``AA1D1Q01Q1QB1/CILO1``. These are the bases that signal references in the
    signal list extend (e.g. ``.../CILO1.EnaCls``).
    """
    addresses: List[str] = []
    for lnode in root.findall(".//scl:LNode", namespaces):
        ied = lnode.get("iedName", "")
        ld = lnode.get("ldInst", "")
        prefix = lnode.get("prefix", "")
        ln_class = lnode.get("lnClass", "")
        ln_inst = lnode.get("lnInst", "")
        if ied and ld and ln_class:
            addresses.append(f"{ied}{ld}/{prefix}{ln_class}{ln_inst}")
    return addresses


def resolve_parent_ied(ieds: List[str], dut: str) -> str | None:
    """Return the IED name that the DUT (device under test) belongs to.

    The DUT is the LD/LN base of the assessed signal, e.g. ``AA1D1Q01Q1QB1``.
    The owning IED is the one whose name is a prefix of the DUT, e.g.
    ``AA1D1Q01Q1``.
    """
    return next((ied for ied in ieds if ied in dut), None)


def verify_addresses_in_scd(signal_bases: List[str], scd_addresses: List[str]) -> List[str]:
    """Return the list of signal bases that are NOT present in the SCD (empty == all OK).

    ``signal_bases`` are signal references trimmed to their LNode base (everything
    before the first '.'), which is what can be matched against the SCD LNode list.
    """
    scd_set = set(scd_addresses)
    return [base for base in signal_bases if base not in scd_set]


# --------------------------------------------------------------------------- #
# IEC 61131-3 (PLCOpen) FBD parsing -> boolean expression + addresses
# --------------------------------------------------------------------------- #
def _strip_namespaces(tree: ET.ElementTree) -> ET.ElementTree:
    for elem in tree.iter():
        if "}" in elem.tag:
            elem.tag = elem.tag.split("}", 1)[1]
    return tree


_FBD_INPUT_NAME = re.compile(r"^Input[1-9][0-9]*$")
_FBD_BLOCK_TYPES = {"AND", "OR", "XOR", "NOT"}


def _build_expression(node_id, in_vars, blocks, block_inputs, _seen=None) -> str:
    """Recursively turn an FBD network into a boolean expression over Input1..N.

    The FBD file may come from a third party, so variable names and block types
    are checked against a whitelist here; the resulting string is then parsed and
    validated again by ``logic.parse_logic`` (it is never ``eval``-ed).
    """
    _seen = set() if _seen is None else _seen
    if node_id in _seen:
        raise ValueError(f"FBD network has a cycle at localId {node_id!r}")
    if node_id in in_vars:
        name = (in_vars[node_id] or "").strip()
        if not _FBD_INPUT_NAME.match(name):
            raise ValueError(f"FBD inVariable {name!r} (localId {node_id}) is not of the "
                             f"form Input1..InputN")
        return name
    if node_id in blocks:
        block_type = blocks[node_id].upper()
        if block_type not in _FBD_BLOCK_TYPES:
            raise ValueError(f"unsupported FBD block type {blocks[node_id]!r} "
                             f"(localId {node_id}); supported: AND, OR, XOR, NOT")
        parts = []
        for ref_id, negated in block_inputs.get(node_id, []):
            sub = _build_expression(ref_id, in_vars, blocks, block_inputs,
                                    _seen | {node_id})
            if negated:
                sub = f"not ({sub})"
            parts.append(sub)
        if not parts:
            raise ValueError(f"FBD block {block_type} (localId {node_id}) has no inputs")
        if block_type == "NOT":
            if len(parts) != 1:
                raise ValueError(f"FBD NOT block (localId {node_id}) must have one input")
            return f"(not ({parts[0]}))"
        if block_type == "AND":
            return "(" + " and ".join(parts) + ")"
        if block_type == "OR":
            return "(" + " or ".join(parts) + ")"
        return "(" + " ^ ".join(parts) + ")"
    raise ValueError(f"FBD connection refers to unknown localId {node_id!r}")


def parse_fbd(xml_path: str) -> List[Dict]:
    """Parse a PLCOpen IEC 61131-3 FBD file into per-POU logic descriptors.

    Each descriptor is a dict:
      {
        "pou": <name>,
        "expressions": [<boolean expression per outVariable>],
        "control_vars":   [<interface input var names>],
        "assess_vars":    [<interface output var names>],
        "control_addresses": [<61850 address from <documentation> per input>],
        "assess_addresses":  [<61850 address from <documentation> per output>],
      }

    The 61850 address is read from the variable's ``<documentation>/<xhtml>`` text
    (a common convention for carrying the IEC 61850 reference alongside the logic).
    """
    tree = _strip_namespaces(ET.parse(xml_path))
    root = tree.getroot()
    results: List[Dict] = []

    for pou in root.findall(".//pou"):
        blocks: Dict[str, str] = {}
        block_inputs: Dict[str, List[Tuple[str, bool]]] = {}
        in_vars: Dict[str, str] = {}
        out_connections: Dict[str, str] = {}
        out_var_expr: Dict[str, str] = {}

        for block in pou.findall(".//block"):
            bid = block.attrib["localId"]
            blocks[bid] = block.attrib["typeName"]
            ins: List[Tuple[str, bool]] = []
            for var in block.findall(".//inputVariables/variable"):
                conn = var.find("connectionPointIn/connection")
                if conn is not None:
                    ins.append((conn.attrib["refLocalId"],
                                var.attrib.get("negated", "false") == "true"))
            block_inputs[bid] = ins

        for var in pou.findall(".//inVariable"):
            in_vars[var.attrib["localId"]] = var.find("expression").text

        for var in pou.findall(".//outVariable"):
            vid = var.attrib["localId"]
            out_var_expr[vid] = var.find("expression").text
            conn = var.find("connectionPointIn/connection")
            if conn is not None:
                out_connections[vid] = conn.attrib["refLocalId"]

        expressions = [_build_expression(src, in_vars, blocks, block_inputs)
                       for src in out_connections.values()]

        def _addr(elem) -> str:
            doc = elem.find(".//documentation")
            if doc is not None:
                x = doc.find(".//xhtml")
                if x is not None and x.text and ("/" in x.text or "." in x.text):
                    return x.text.strip()
            return ""

        in_elems = pou.findall(".//interface//inputVars//variable")
        out_elems = pou.findall(".//interface//outputVars//variable")

        results.append({
            "pou": pou.attrib["name"],
            "expressions": expressions,
            "control_vars": [e.attrib["name"] for e in in_elems],
            "assess_vars": [e.attrib["name"] for e in out_elems],
            "control_addresses": [_addr(e) for e in in_elems],
            "assess_addresses": [_addr(e) for e in out_elems],
        })

    return results
