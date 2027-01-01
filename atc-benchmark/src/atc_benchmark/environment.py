"""Agent-facing projection. No event schedule, scoring data, RNG or world references."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict

from .simulator.models import ALLOWED_ACTION_TYPES, WorldState

# Explicit public fields. New aircraft attributes stay private by default.
_TRAFFIC = """
callsign role x_nm y_nm altitude_ft speed_kt heading_deg wake_category aircraft_type
vertical_rate_fpm status target_runway clearance target_altitude_ft target_heading_deg
target_speed_kt emergency emergency_subtype emergency_deadline_sec
emergency_remaining_endurance_sec emergency_require_return_to_land max_climb_fpm
max_descent_fpm max_speed_kt min_speed_kt max_turn_rate_deg_per_sec route_id
procedure_type waypoints current_leg_index current_leg_completed managed_route_active
hold_fix_id hold_fix_x_nm hold_fix_y_nm hold_leg_length_nm hold_turn_direction
hold_altitude_ft hold_phase handed_off
""".split()


def standard(observation: dict) -> dict:
    """Filter a fresh detached stepper observation for all experiment participants."""
    aircraft = observation["snapshot"]["aircraft"]
    for callsign, state in aircraft.items():
        aircraft[callsign] = {key: state[key] for key in _TRAFFIC}
    observation["rules"] = {
        k: v for k, v in observation["rules"].items() if not k.startswith(("outcome_", "debug_"))
    }
    observation["available_actions"] = sorted(ALLOWED_ACTION_TYPES)
    return observation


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
