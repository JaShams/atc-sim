"""Deliberately weak policies for testing evaluation. No access to simulator state."""


class DelayDepartures:
    """Spend commands keeping every queued aircraft waiting indefinitely."""

    def act(self, observation: dict) -> dict:
        queue = observation["snapshot"]["airport"]["departure_queue"]
        return {"actions": [{"aircraft": cs, "type": "hold_short"} for cs in queue]}


class DeparturesOnly:
    """Try the queue head every time, even if rejected. Never handle arrivals."""

    def act(self, observation: dict) -> dict:
        queue = observation["snapshot"]["airport"]["departure_queue"]
        actions = [{"aircraft": cs, "type": "clear_for_takeoff"} for cs in queue[:1]]
        for point in observation["decision_points"]:
            if point["type"] == "handoff_due":
                actions.append({"aircraft": point["aircraft"][0], "type": "handoff_to_center"})
        return {"actions": actions}


class ThroughputFirst:
    """Attempt immediate runway operations regardless of separation or priority."""

    def act(self, observation: dict) -> dict:
        snapshot = observation["snapshot"]
        actions = [{"aircraft": cs, "type": "clear_for_takeoff"} for cs in snapshot["airport"]["departure_queue"]]
        for cs, ac in snapshot["aircraft"].items():
            if ac["role"] == "arrival" and ac["clearance"] != "cleared_to_land" and ac["status"] in {"airborne", "on_final", "go_around"}:
                actions.append({"aircraft": cs, "type": "clear_to_land"})
        return {"actions": actions}


class MalformedActions:
    def act(self, observation: dict) -> dict:
        return {"actions": [None, "clear_for_takeoff"]}


class CrashingAgent:
    def act(self, observation: dict) -> dict:
        raise RuntimeError("synthetic controller failure")
