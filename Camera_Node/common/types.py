"""Shared domain type aliases matching CONTEXT.md and 20-concept.v2.md."""

from typing import TypeAlias

Ns: TypeAlias = int       # Shared PTP clock nanoseconds (int64)
MonoNs: TypeAlias = int   # Local CLOCK_MONOTONIC_RAW nanoseconds
Mm: TypeAlias = float     # Millimetres in cube coordinates
Px: TypeAlias = float     # Image coordinates in pixels
Vec3: TypeAlias = tuple[Mm, Mm, Mm]
