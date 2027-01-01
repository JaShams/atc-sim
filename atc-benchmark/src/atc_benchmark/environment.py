"""Agent-facing projection. No event schedule, scoring data, RNG or world references."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict

from .simulator.models import WorldState


def observation_for(world: WorldState, context: dict, tick_id: int) -> dict:
    """One observation version per tick, after events and before command execution."""
    rules = asdict(world.rules)
    rules.pop("command_delay_seed")
    return {
        "observation_id": f"obs-{tick_id}",
        "time_sec": world.time_sec,
        "tick_sec": world.tick_sec,
        "decision_points": deepcopy(context["decision_points"]),
        "trigger_context": deepcopy(context["trigger_context"]),
        "snapshot": world.snapshot(),
        "rules": rules,
    }
