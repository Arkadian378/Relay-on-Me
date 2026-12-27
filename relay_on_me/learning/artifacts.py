"""Location of the frozen protocol and its local checkpoint files."""
from pathlib import Path

from relay_on_me import ROOT

PROTOCOL = Path(__file__).with_name("final_protocol.json")


def checkpoint(arm, seed, source):
    name = f"update-{source['update']:06d}.pt"
    return ROOT/".dist"/"training"/f"{arm}-500k-{seed}"/"checkpoints"/name
