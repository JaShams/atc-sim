"""Synchronous controller scheduling. Clocks and state transitions belong to the stepper."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import TYPE_CHECKING

from .agents.base import Agent, extract_actions

if TYPE_CHECKING:
    from .simulator.engine import SimulationStepper


def invocation_due(stepper: SimulationStepper, interval_ticks: int | None) -> bool:
    context = stepper.begin_tick()
    if interval_ticks is None:
        return bool(context["decision_points"])
    return stepper.tick_id % interval_ticks == 0


def _invoke(stepper: SimulationStepper, agent: Agent, policy: Callable[[dict], dict] | None) -> None:
    observation = stepper.observe()
    if policy is not None:
        observation = policy(observation)
    try:
        output = agent.act(deepcopy(observation))
    except Exception as exc:  # noqa: BLE001
        error = {"type": type(exc).__name__, "message": str(exc)}
        stepper.submit_actions(
            [],
            malformed=[{
                "action": None, "reason": "agent_exception",
                "exception_type": error["type"], "exception_message": error["message"],
            }],
            observation=observation,
            agent_exception=error,
        )
    else:
        actions, malformed = extract_actions(output)
        stepper.submit_actions(actions, malformed=malformed, observation=observation)


def run_episode(
    stepper: SimulationStepper, agent: Agent, max_ticks: int, interval_ticks: int | None,
    *, observation_policy: Callable[[dict], dict] | None = None, record_boundaries: bool = False,
) -> None:
    if interval_ticks is not None and (type(interval_ticks) is not int or interval_ticks < 1):
        raise ValueError("interval_ticks must be a positive integer")
    if type(max_ticks) is not int or max_ticks < 0:
        raise ValueError("max_ticks must be a nonnegative integer")
    initial = stepper.world.snapshot() if record_boundaries else None
    for index in range(max_ticks):
        if invocation_due(stepper, interval_ticks):
            _invoke(stepper, agent, observation_policy)
        record = stepper.finish_tick(periodic=interval_ticks is not None)
        if record_boundaries:
            if index == 0:
                record["initial_state"] = initial
            record["end_state"] = stepper.world.snapshot()
        if stepper.is_complete():
            break
    stepper.finalize("completed" if stepper.is_complete() else "timeout")
