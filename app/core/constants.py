"""Amounts are integers in minor currency units (kopecks), stored as BIGINT."""

MIN_OPERATION_AMOUNT = 1

MAX_OPERATION_AMOUNT = 10**12
"""Guards against absurd input and BIGINT overflow."""
