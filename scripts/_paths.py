"""Shared path configuration.

All locations are overridable via environment variables so the pipeline can
run against any storage layout:

    HL_DATA_DIR     raw API snapshots            (default: ./data)
    RESULTS_DIR     intermediate tables and text (default: ./results)
    FIGURES_DIR     output figures               (default: ./figures)
"""
import os

DATA_DIR = os.environ.get("HL_DATA_DIR", "data")
RESULTS_DIR = os.environ.get("RESULTS_DIR", "results")
FIGURES_DIR = os.environ.get("FIGURES_DIR", "figures")

for _d in (DATA_DIR, RESULTS_DIR, FIGURES_DIR):
    os.makedirs(_d, exist_ok=True)

# Public address under study (Hyperliquid core perp market).
ADDRESS = "0xFf84dd888De8ac2ed9A44860dC44e57025D68f1D"
