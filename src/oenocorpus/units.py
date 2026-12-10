"""Closed list of units allowed in a fact's `quantity`."""

UNITS: frozenset[str] = frozenset({
    "g/hL", "mg/L", "g/L", "mL/hL", "g/100kg", "mL/100kg", "mg/kg",
    "°C", "%vol", "pH", "NTU", "meq/L", "bar", "min", "h", "d",
    "CFU/mL", "cells/mL", "°Brix", "°Babo", "ratio",
})
