"""Count registered attractions separately from planned visits or daily operation."""
import re
from collections import defaultdict

from .park import RIDES, WATER, name

# Ride IDs in the project register. Poseidon and Atlantica belong to both categories.
COASTERS = {2, 4, 6, 9, 25, 27, 46, 58, 70, 76, 86, 87, 89, 93}
GROUPS = {
    "all": ("rides", RIDES),
    "water": ("water rides", WATER),
    "coasters": ("roller coasters", COASTERS),
    "seasonal": ("seasonal rides", {k for k, r in RIDES.items() if r["season_group"] == "seasonal"}),
}
AREAS = {r["area"].lower(): r["area"] for r in RIDES.values()}
SUBJECTS = {"rides": "all", "attractions": "all", "rides and attractions": "all",
            "water rides": "water", "water attractions": "water", "seasonal rides": "seasonal",
            "roller coasters": "coasters", "rollercoasters": "coasters", "coasters": "coasters"}


def direct_query(text, chat):
    """Resolve short, unambiguous questions before the planning or retrieval tools."""
    q = " ".join(re.sub(r"[^\w]+", " ", text.lower()).split())
    previous = chat.get("catalogue")
    if q in {"which ones", "which ones are they", "what are they", "what are their names",
             "show me", "show them", "show me all of them", "list them", "list them all",
             "can you list them", "name them", "show me the list", "show all"} and previous and previous["group"] != "clarify":
        return {**previous, "list_names": True}
    if q in {"how many", "how many are there", "how many of them", "how many in total"}:
        if previous and previous["group"] != "clarify":
            return {**previous, "list_names": False}
        if chat.get("itinerary") and chat.get("last_kind") == "plan":
            return {"group": "trip"}
        return {"group": "clarify"}
    q = re.sub(r"^(?:(?:can|could|would) you |please |tell me |give me |i want to know )+", "", q)
    show = bool(re.match(r"(?:show|list|name|which|what |a list of )", q))
    q = re.sub(r"^(?:what (?:is|s|are) |how many |which |what |list |show (?:me )?|name |a list of |"
               r"the |total |number of |all (?:the )?|different |about |how about |and )+", "", q)
    q = re.sub(r" (?:please|altogether|in total)$", "", q)
    q = re.sub(r"^(?:there are |of them are )", "", q)
    q = re.sub(r" (?:are there|are available|do you have|does (?:the park|europa park|parkpilot) have|"
               r"do you (?:cover|support|list)|can you plan for|are listed|are included)(?= |$)", "", q)
    match = re.fullmatch(r"(.+?) (?:(?:are )?(?:at|in|on|for) )(.+)", q)
    area = ""
    if match:
        q, place = match.groups()
        if place in {"my plan", "my trip", "my itinerary", "my route", "this itinerary", "the itinerary"}:
            if q in {"attractions", "rides", "stops"}:
                return {"group": "trip", "list_names": show}
            return None
        if place in AREAS:
            area = AREAS[place]
        elif place not in {"europa park", "europapark", "the park", "this park", "parkpilot",
                           "this app", "the app", "your database", "the catalogue", "your list"}:
            return None
    if q in SUBJECTS:
        return {"group": SUBJECTS[q], "area": area, "list_names": show and "number of" not in text.lower()}
    return None


def catalogue_answer(chat, group="all", area="", list_names=False):
    if group == "clarify":
        return "Do you mean the number of rides in ParkPilot, the stops on your itinerary, or a particular type of ride?"
    if group not in {*GROUPS, "trip"}:
        return "I can count rides by themed area or list water rides, seasonal rides and roller coasters."
    if group == "trip":
        if not chat.get("itinerary"):
            return "You don't have an itinerary yet. I can count the stops once you have a route."
        keys = [s["ride_id"] for s in chat["itinerary"]["stops"]]
        n = len(keys)
        label = "Your last itinerary" if chat.get("dirty") else "Your itinerary"
        result = f"{label} has {n} {'stop' if n == 1 else 'stops'}."
        if len(set(keys)) < n:
            result += f" That includes repeat visits to some of the {len(set(keys))} distinct rides."
        if list_names:
            result += "\n" + " → ".join(map(name, keys))
        return result
    label, members = GROUPS[group]
    keys = [k for k, r in RIDES.items() if k in members and (not area or r["area"] == area)]
    if len(keys) == 1:
        label = label.removesuffix("s")
    result = f"ParkPilot covers {len(keys)} {label}"
    result += f" in the {area} area." if area else " at Europa-Park."
    if list_names or area or len(keys) <= 5:
        by_area = defaultdict(list)
        for k in keys:
            by_area[RIDES[k]["area"]].append(name(k))
        result += "".join(f"\n{a} — {', '.join(by_area[a])}" for a in sorted(by_area))
    elif group == "all":
        result += " I can list them by themed area or check estimated waits for a visit date."
    return result
