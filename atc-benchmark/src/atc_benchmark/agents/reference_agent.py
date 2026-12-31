"""Periodic single-runway reference controller using only published observations.

Reserve one approach at a time. Stage other arrivals above the approach,
then vector each back onto final. These are simulator policies, not ATC advice.
"""

from __future__ import annotations

from math import atan2, cos, degrees, hypot, radians, sin


def _radius(ac: dict) -> float:
    return hypot(ac["x_nm"], ac["y_nm"])


def _turn(ac: dict, dx: float, dy: float, tolerance: float = 5) -> dict | None:
    heading = round(degrees(atan2(dx, dy))) % 360
    current = ac["target_heading_deg"] if ac["target_heading_deg"] is not None else ac["heading_deg"]
    if abs((current - heading + 180) % 360 - 180) > tolerance:
        return {"type": "assign_heading", "heading": heading}
    return None


def _altitude(ac: dict, target: float) -> dict | None:
    if ac["target_altitude_ft"] != target and ac["altitude_ft"] != target:
        return {"type": "assign_altitude", "altitude_ft": target}
    return None


def _stage(ac: dict, airport: dict, altitude: float) -> dict | None:
    if ac["status"] == "holding":
        return None
    fixes = airport.get("layout", {}).get("fixes", [])
    if fixes:
        return {
            "type": "hold_at_waypoint",
            "waypoint": fixes[0]["id"],
            "leg_length_nm": 3,
            "turn_direction": "right",
            "hold_altitude_ft": altitude,
        }
    # Without a published fix, fly a wide circuit above the approach.
    if climb := _altitude(ac, altitude):
        return climb
    x, y = ac["x_nm"], ac["y_nm"]
    return _turn(ac, x, y) if _radius(ac) < 12 else _turn(ac, y, -x, tolerance=25)


def _threshold_restricted(zones: list[dict]) -> bool:
    # Conservative bounding-box veto. No general polygon route planner.
    for zone in zones:
        points = zone["vertices"]
        if all(min(p[k] for p in points) <= 0 <= max(p[k] for p in points) for k in ("x_nm", "y_nm")):
            return True
    return False


def _approach(ac: dict, axis: tuple[float, float], rules: dict, available: bool) -> dict | None:
    if ac["status"] == "holding":
        return {"type": "exit_hold"}
    if ac["managed_route_active"] and ac["current_leg_index"] < len(ac["waypoints"]):
        return None

    x, y = ac["x_nm"], ac["y_nm"]
    ux, uy = axis
    # The simulator accepts either end of the active runway.
    if x * ux + y * uy > 0:
        ux, uy = -ux, -uy
    along = -(x * ux + y * uy)
    cross = abs(x * uy - y * ux)
    heading = radians(ac["heading_deg"])
    aligned = sin(heading) * ux + cos(heading) * uy >= cos(radians(35))
    ceiling = along * rules["approach_glideslope_ft_per_nm"] + rules["approach_max_intercept_above_glideslope_ft"]
    if available and aligned and along <= 15 and cross <= 3 and ac["altitude_ft"] <= ceiling:
        return {"type": "clear_to_land"}

    urgent = ac["emergency_remaining_endurance_sec"] is not None
    target = max(rules["min_altitude_ft"], 1000 if urgent else 2000)
    if ac["altitude_ft"] > target and (urgent or ac["altitude_ft"] > ceiling):
        if descent := _altitude(ac, target):
            return descent
    expedite = min(rules["max_speed_kt"], ac["max_speed_kt"] or rules["max_speed_kt"])
    if urgent and ac["speed_kt"] < expedite and cross > 3 and ac["target_speed_kt"] != expedite:
        return {"type": "assign_speed", "speed_kt": expedite}
    if urgent and cross <= 3:
        return _turn(ac, ux, uy)
    if cross <= 1 and along >= 5 and ac["altitude_ft"] <= ceiling:
        return _turn(ac, -x, -y)
    if cross <= 1 and ac["altitude_ft"] > ceiling:
        return _turn(ac, -ux, -uy)
    # Intercept an extended centerline rather than just flying parallel to it.
    intercept = 1 if urgent else 8
    return _turn(ac, -ux * intercept - x, -uy * intercept - y)


def _departure(ac: dict, lead: dict | None, axis: tuple[float, float], rules: dict) -> dict | None:
    if _radius(ac) >= rules["handoff_min_distance_nm"]:
        return {"type": "handoff_to_center"}
    if ac["speed_kt"] < rules["min_speed_kt"] and ac["target_speed_kt"] is None:
        return {"type": "assign_speed", "speed_kt": rules["max_speed_kt"]}
    ux, uy = axis
    if lead and _radius(ac) < 3 and lead["x_nm"] * ux + lead["y_nm"] * uy > 0:
        # A reciprocal approach can put a climbing departure head-on
        # with the arrival. Turn across the runway axis after rotation.
        sign = -1 if lead["x_nm"] * uy > lead["y_nm"] * ux else 1
        return _turn(ac, sign * uy, -sign * ux)
    if rules["airspace_exit_distance_nm"] < rules["handoff_min_distance_nm"]:
        # A radial handoff gate can lie beyond an axis-aligned exit.
        return _turn(ac, ux + uy, uy - ux)
    return None


class ReferenceAgent:
    def act(self, observation: dict) -> dict:
        state, rules = observation["snapshot"], observation["rules"]
        airport = state["airport"]
        traffic = state["aircraft"].values()
        runway = airport["active_runway"]
        angle = radians(int(runway) * 10)
        axis = sin(angle), cos(angle)
        wind_blocked = any(d["type"] == "wind_runway_mismatch" for d in observation["decision_points"])
        available = not airport["runway_occupied_by"] and not wind_blocked
        arrivals = sorted(
            (
                a
                for a in traffic
                if a["role"] == "arrival" and a["status"] in {"airborne", "on_final", "go_around", "holding"}
            ),
            key=lambda a: (
                a["clearance"] != "cleared_to_land",
                not a["emergency"],
                a["altitude_ft"],
                _radius(a),
                a["callsign"],
            ),
        )
        lead = arrivals[0] if arrivals else None
        actions: list[dict] = []
        for ac in traffic:
            if ac["status"] != "airborne_departure" or ac["handed_off"]:
                continue
            if departure := _departure(ac, lead, axis, rules):
                actions.append({"aircraft": ac["callsign"], **departure})

        queue = airport["departure_queue"]
        if available and queue and (not lead or not lead["emergency"] and lead["clearance"] is None):
            # Leave room for climb-out and respect the validator's projected
            # runway distance even for traffic well off the centerline.
            protected = any(
                _radius(ac) < 10
                or 0 < -(ac["x_nm"] * axis[0] + ac["y_nm"] * axis[1]) < rules["runway_arrival_protection_nm"]
                for ac in arrivals
            )
            if not protected and not any(a["status"] == "airborne_departure" and _radius(a) < 5 for a in traffic):
                actions.append({"aircraft": queue[0], "type": "clear_for_takeoff"})
                available = False

        for index, ac in enumerate(arrivals):
            command: dict | None
            if ac["clearance"] == "cleared_to_land":
                continue
            if index:
                level = max(5000, rules["min_altitude_ft"]) + index * rules["min_vertical_ft"]
                command = _stage(ac, airport, max(level, ac["altitude_ft"]))
            elif _threshold_restricted(rules["restricted_zones"]):
                command = _turn(ac, ac["x_nm"], ac["y_nm"])
            elif airport["runway_occupied_by"] and ac["status"] == "on_final" and _radius(ac) < 3:
                command = {"type": "go_around"}
            elif wind_blocked or (airport["runway_occupied_by"] and airport["runway_occupied_until_sec"] is None):
                command = _turn(ac, ac["x_nm"], ac["y_nm"])
            else:
                command = _approach(ac, axis, rules, available and ac["target_runway"] in {None, runway})
            if command:
                actions.append({"aircraft": ac["callsign"], **command})
        return {"actions": actions}
