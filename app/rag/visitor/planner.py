"""Time-dependent insertion and local search on the park walking matrix."""
from collections import Counter
from math import ceil, sqrt

from .park import DISTANCE, POPULAR, clock, name, needs_adult, restriction, visit_minutes


def buffer(route):
    # Root-sum-square of the two validation MAEs. A heuristic, not a confidence bound.
    return ceil(sqrt(sum((6.76 if key in POPULAR else 2.39) ** 2 for key in route)))


def window(v, forecast):
    start = forecast.opens if v.at_opening or v.full_day else v.start
    requested = start + v.duration if v.duration else v.end
    limit = min(requested or forecast.closes, forecast.closes)
    if v.morning:
        limit = min(limit, 720)
    return start, limit, requested


def simulate(v, f, route, detailed=False):
    start, limit, requested = window(v, f)
    now, last = start, v.origin
    speed = 55 if v.slow else 70
    walking = waiting = visits = distance = 0
    stops = []
    for index, key in enumerate(route):
        pause = v.rest if index == len(route) // 2 else 0
        metres = DISTANCE[last][key]
        walk = ceil(metres / speed)
        arrival = now + pause + walk
        estimate, status = f.get(key, arrival)
        if estimate is None or arrival >= limit:
            return None
        queue = ceil(estimate)
        visit = visit_minutes(key)
        now = arrival + queue + visit
        if now > limit:
            return None
        if detailed:
            stops.append(dict(ride_id=key, attraction=name(key), break_before=pause,
                              walk_m=metres, walk_min=walk, arrival=clock(arrival),
                              slot=clock(arrival // 10 * 10), predicted_wait=estimate,
                              queue_min=queue, visit_min=visit, finish=clock(now),
                              adult_required=needs_adult(v, key), estimated_duration=key == 61))
        walking += walk
        distance += metres
        waiting += queue
        visits += visit
        last = key
    back = ceil(DISTANCE[last][0] / speed)
    now += back
    walking += back
    distance += DISTANCE[last][0]
    reserve = buffer(route)
    if now + reserve > limit:
        return None
    if not detailed:
        return (now + reserve + (walking if v.slow else 0), walking, distance)
    return dict(date=f.day, start=clock(start), origin=name(v.origin), origin_id=v.origin, deadline=clock(limit),
                requested_minutes=requested - start if requested else None,
                available_min=limit-start, stops=stops, return_min=back, return_m=DISTANCE[last][0],
                return_at=clock(now), walking_min=walking, walking_m=distance, queue_min=waiting,
                visits_min=visits, rest_min=v.rest, reserve_min=reserve, spare_min=limit-now-reserve)


def optimise(v, f):
    """Prefer named rides. Re-evaluate every downstream wait after each change."""
    requested = v.must + [k for k in v.optional if k not in v.must]
    start, limit, target = window(v, f)
    reasons = {}
    usable = set()
    for k in f.ids:
        reason = restriction(v, k)
        if not reason and f.get(k, start)[0] is None:
            reason = f.get(k, start)[1]
        if reason:
            reasons[k] = reason
        else:
            usable.add(k)

    order = []
    cap = v.count or 50

    def improve(route):
        for _ in range(4):
            best, score = route, simulate(v, f, route)
            for i in range(len(route)):
                for j in range(i + 1, len(route)):
                    trial = route[:i] + route[i:j+1][::-1] + route[j+1:]
                    cost = simulate(v, f, trial)
                    if cost and cost < score:
                        best, score = trial, cost
            if best == route:
                break
            route = best
        return route

    def insert(route, candidates):
        while len(route) < cap:
            options = []
            for k in sorted(set(candidates)):
                for i in range(len(route) + 1):
                    trial = route[:i] + [k] + route[i:]
                    cost = simulate(v, f, trial)
                    if cost:
                        options.append((cost, k, trial))
            if not options:
                break
            _, selected, route = min(options)
            candidates.remove(selected)
            route = improve(route)
        return route

    for group in (v.must, v.optional):
        order = insert(order, [k for k in group if k in usable and k not in order])
    fill = not v.only and bool(v.duration or v.end or v.full_day or v.count or v.choose)
    if fill:
        order = insert(order, list(usable.difference(order)))
    # Extra stops can move a later visit into a shorter queue slot.
    for k in (Counter(requested) - Counter(order)).elements():
        upgraded = insert(order, [k] if k in usable else [])
        if len(upgraded) == len(order):
            alternatives = []
            for i, old in enumerate(order):
                if k not in usable or old in requested:
                    continue
                test = insert(order[:i] + order[i+1:], [k])
                if len(test) == len(order):
                    alternatives.append((simulate(v, f, test), test))
            if alternatives:
                upgraded = min(alternatives)[1]
        order = upgraded
    if fill:
        order = insert(order, list(usable.difference(order)))
    omitted = []
    for k in (Counter(requested) - Counter(order)).elements():
        reason = reasons.get(k)
        if not reason:
            reason = ("the requested number of stops was reached" if len(order) >= cap else
                      "no slot found before the deadline including the return and reserve")
        omitted.append(dict(ride_id=k, attraction=name(k), reason=reason))
    if not order:
        return None, omitted
    plan = simulate(v, f, order, True)
    plan.update(requested=len(requested), matched=len(requested)-len(omitted),
                omitted=omitted, target_count=v.count, hours=f.hours, missing_indicators=f.missing)
    if v.only or not fill:
        plan["reason"] = "The plan covers the selected rides only."
    elif len(order) >= cap:
        plan["reason"] = "The requested stop count has been reached."
    elif not usable.difference(order):
        plan["reason"] = "There are no other eligible rides in this selection."
    else:
        plan["reason"] = "No further ride fits into this order with the return and reserve included."
    return plan, omitted


def describe(plan, omitted, v, f):
    start, limit, target = window(v, f)
    lines = [f.label()]
    if target and target > limit:
        lines.append(f"I used {clock(limit)} as the latest return within the supported hours and your time window.")
    if plan:
        p = plan
        n = len(p["stops"])
        elapsed = p["available_min"] - p["reserve_min"] - p["spare_min"]
        title = f"{n} stop{'s' if n != 1 else ''} in about {elapsed} minutes including the return walk"
        if p["requested"]:
            title += f". The route covers {p['matched']} of {p['requested']} named visits"
        if v.count and n < v.count:
            lines.append(f"I couldn't fit {v.count} stops into {p['available_min']} minutes with walking, queues and visits.")
        lines.append(title + f". Start at {p['origin']} at {p['start']}.")
        for i, stop in enumerate(p["stops"], 1):
            if stop["break_before"]:
                lines.append(f"Take a {v.rest}-minute break.")
            note = " An adult must ride too." if stop["adult_required"] else ""
            if stop["estimated_duration"]:
                note += " Ride duration estimated at 5 min."
            if n <= 6 or i <= 2 or stop["ride_id"] in v.must + v.optional or note:
                lines.append(f"{i}. {stop['arrival']} {stop['attraction']} — walk {stop['walk_min']} min, "
                             f"queue ~{stop['queue_min']} min, visit {stop['visit_min']} min, "
                             f"finish {stop['finish']}.{note}")
        if n > 6:
            lines.append("Full order: " + " → ".join(s["attraction"] for s in p["stops"]) + ".")
        lines.append(f"Walk {p['return_min']} min back to the entrance by about {p['return_at']}.")
        lines.append(f"Time available: {p['available_min']} min. Totals in minutes: {p['walking_min']} walking ({p['walking_m']} m), "
                     f"{p['queue_min']} queuing, {p['visits_min']} on visits, {p['rest_min']} on breaks, "
                     f"{p['reserve_min']} reserved for delays and {p['spare_min']} spare. {p['reason']}")
        lines.append("Queue times are estimates. Longer queues can delay the return.")
    else:
        lines.append("I couldn't fit a visit and the walk back into this window. Try an earlier start or another date.")
    for item in omitted:
        lines.append(f"Skipped {item['attraction']} — {item['reason']}.")
    if v.morning and any("slot" in item["reason"] for item in omitted):
        # Explain the time needed without silently extending the requested morning.
        longer = v.model_copy(update={"morning":False, "only":True})
        alternative, missing = optimise(longer, f)
        if alternative and not missing:
            lines.append(f"All {len(alternative['stops'])} named visits would mean returning at about "
                         f"{alternative['return_at']}, after noon.")
        lines.append("The morning ends at noon. Would you like to extend the visit into the afternoon?")
    if plan and not (v.duration or v.end or v.full_day or v.only or v.count or v.morning):
        lines.append("Would you like to add more rides? If so, tell me when you need to leave.")
    return "\n".join(lines)
