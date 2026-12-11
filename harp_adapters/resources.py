"""Locate source evidence distributed with the researcher wheel or checkout."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def resource_path(relative):
    checkout=ROOT/relative
    if checkout.exists():
        return checkout
    return ROOT/"harp_adapters/data"/relative
