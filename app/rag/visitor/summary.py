"""Describe the agent's computed schedule without making another model call."""


def introduction(plan):
    stops = plan["stops"]
    if not stops:
        return "No ride fits the current visit constraints."
    first = stops[0]
    start = f"I'd start with {first['attraction']} at {first['arrival']}"
    if len(stops) > 1:
        second = stops[1]
        if second["ride_id"] == first["ride_id"]:
            start += f" and ride it again at {second['arrival']}"
        else:
            walk = second["walk_min"]
            following = f"walk {walk} min to" if walk else "head to"
            start += f", then {following} {second['attraction']}"
    elapsed = sum(plan[k] for k in ("walking_min", "visits_min", "queue_min", "rest_min"))
    hours, minutes = divmod(elapsed, 60)
    duration = " ".join(x for x in (f"{hours} hr" if hours else "", f"{minutes} min" if minutes else "") if x)
    count = len(stops)
    subject = "This visit takes" if count == 1 else f"These {count} stops take"
    return (f"{start}. {subject} about {duration} including the return walk. "
            f"You should be back at the entrance around {plan['return_at']}.")
