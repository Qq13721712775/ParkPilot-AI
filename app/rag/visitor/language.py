"""Check high-impact English constraints and recover simple edits without a model call."""
import re
from datetime import datetime, timedelta

from retrieve import NAMES, mentioned_rides, normalise
from .park import LOCAL, today

WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
DELEGATE = (r"no (?:particular )?(?:preference|must|priority|priorit|specific|favourite|favorite)|"
            r"you (?:can )?(?:choose|decide|pick|recommend|suggest)|surprise me|maximi[sz]|as many|"
            r"(?:recommend|choose|pick|decide|select|plan) (?:for me|anything|the rides|what|whatever)|"
            r"(?:for you|free) to (?:decide|choose|pick)|your (?:choice|call)|up to you|anything (?:is fine|goes)|whatever|fit in as much|most rides|don't mind|no specific")
EXCLUSIVE = (r"\b(?:only|just)\s+(?:(?:really )?want(?: to)?\s+|(?:do|go on|ride|visit|these|the)\s+)"
             r"(?!(?:have|got|spend|stay)\b)|\bnothing else\b|\bno (?:other|extra|more) rides\b")
TIME_LIMIT = r"\bonly (?:have|got|get|stay|spend|\d+|a few|six|five|four|three|two|one)\b"
PLAN = r"\b(plan|itinerary|visit|ride|go on|route|fit|spend|hours?|minutes?|stops?|rides?|add|remove|skip|replace)\b"


def normal(text):
    return text.strip().casefold().replace("’", "'").strip(" .!?")


def explicit_fields(text):
    """Read units literally. Avoid confusing an age, a clock and a duration."""
    s = normal(text)
    words = re.sub(r"\b(" + "|".join(WORDS) + r")\b", lambda m: str(WORDS.index(m[0])), s)
    result = {}
    day = re.search(r"\b(\d{4}-\d\d-\d\d|tomorrow|today)\b", s)
    if day:
        result["day"] = day[1]
    else:
        month = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)? ([a-z]{3,9})[,]? (20\d\d)\b", s)
        reverse = re.search(r"\b([a-z]{3,9}) (\d{1,2})(?:st|nd|rd|th)?,? (20\d\d)\b", s)
        if month or reverse:
            d, m, y = month.groups() if month else (reverse[2],reverse[1],reverse[3])
            try:
                result["day"] = datetime.strptime(f"{d} {m[:3]} {y}", "%d %b %Y").date().isoformat()
            except ValueError:
                pass
    if "day after tomorrow" in s:
        result["day"] = (today()+timedelta(days=2)).isoformat()
    hours = re.search(r"\b(\d+(?:\.\d+)?)[ -]*(?:hours?|hrs?|h)\b", words)
    mins = re.search(r"\b(\d+)\s*(?:mins?|minutes?)\b", words)
    if hours:
        result["duration"] = int(float(hours[1])*60)
    if mins and not re.search(r"break|lunch|rest|queue|wait", s):
        result["duration"] = result.get("duration", 0) + int(mins[1])
    start = re.search(r"\b(?:at |from |starting |by )?(\d{1,2})(?::(\d\d)\s*(am|pm)?|\s*(am|pm))\b", s)
    if start:
        h, m, meridian = int(start[1]), int(start[2] or 0), start[3] or start[4]
        if meridian:
            h = h % 12 + 12 * (meridian == "pm")
        result["start"] = f"{h:02d}:{m:02d}"
    elif "noon" in s:
        result["start"] = "12:00"
    elif re.search(r"\b(?:at|from|when|park) (?:park )?open(?:ing|s)?\b",s):
        result["start"] = "opening"
    elif re.search(r"\b(?:right now|currently|now)\b",s):
        result.update(start=datetime.now(LOCAL).strftime("%H:%M"), day=result.get("day","today"))
    if re.search(r"\b(whole day|full day|all day|opening (?:to|until) clos\w+)\b",s):
        result["full_day"] = True
    if re.search(r"\bmorning\b",s) and not hours and "start" not in result:
        result["morning"] = True
    count = re.search(r"\b(\d+)\s+(?:rides|stops|attractions|projects)\b",words)
    if count:
        result["count"] = int(count[1])
    if re.search(r"\b(child|son|daughter|kid|boy|girl)\b",s):
        result["child"] = True
    age = re.search(r"\b(\d{1,2})[ -](?:years?|yrs?)[ -]old\b|\baged? (\d{1,2})\b",words)
    height = re.search(r"\b(\d{2,3}(?:\.\d+)?)\s*cm\b|\b([012]\.\d+)\s*m\b",words)
    if age:
        result["age"] = int(age[1] or age[2])
    if height:
        result["height"] = float(height[1]) if height[1] else round(float(height[2])*100,4)
    return result


def validate_patch(text, patch, chat):
    """The assistant cannot grant itself permission to invent preferences or a ride count."""
    s = normal(text)
    facts = explicit_fields(s)
    # A separate "Just A, B and C" clause can be omitted from a tool call.
    selection = re.search(r"(?:^|[.!?;:])\s*(?:just|only)\s+([^.!?;:]+)$", s)
    if selection:
        names = re.split(r"\s*(?:,\s*(?:and\s+)?|&|\band\b)\s*", selection[1])
        rides = [NAMES.get(normalise(name)) for name in names]
        if all(rides):
            patch.update(must=rides, only=True, replace=True)
            patch.pop("optional", None)
    # Empty lists from the tool schema are not instructions to erase earlier choices.
    for field in ("must", "optional", "exclude", "completed"):
        if not patch.get(field):
            patch.pop(field, None)
    if patch.get("replace") and not (patch.get("must") or patch.get("optional")):
        patch.pop("replace")
    if chat["draft"].get("must") and not mentioned_rides(s) and not re.search(r"\b(only|replace|instead|swap|change the rides|start over|twice)\b",s):
        patch.pop("replace", None)
    if "duration" in facts and not re.search(r"half|quarter|\b(?:not|instead of|rather than)\s+\d", s):
        patch.update(duration=facts["duration"])
        patch.pop("end", None)
        patch.pop("full_day", None)
    if "full_day" in facts:
        patch["full_day"] = True
    if "count" not in facts and not re.search(r"\ball (?:of )?(?:the )?(?:rides|attractions)\b", s):
        patch.pop("count", None)
    if "count" in facts:
        patch["count"] = facts["count"]
    if re.search(r"\ball 35\b",s):
        patch.update(count=35, choose=True)
    if not re.search(DELEGATE,s) and chat["pending"] != "preference":
        patch.pop("choose", None)
    if re.search(DELEGATE,s):
        patch["choose"] = True
    if chat["draft"].get("only") and not re.search(r"\b(only|just|others?|more rides|extra|include more|as many|no preference|additional|fill|anything else)\b", s):
        patch.pop("only", None)
    if re.search(TIME_LIMIT,s) and not re.search(EXCLUSIVE,s) and not re.search(r"\b(?:only|just) (?!have|got|get|stay|spend|\d|[a-z]+ hours?)",s):
        patch.pop("only", None)
    if re.search(r"\b(?:don't|do not|not) (?:just|only)\b",s):
        patch.update(only=False)
    elif re.search(EXCLUSIVE,s) and mentioned_rides(s) and not re.search(r"if (?:there|possible)|not only",s):
        patch.update(only=True, replace=True)
        if not (patch.get("must") or patch.get("optional")) and not re.search(r"\b(?:near|already|except|avoid|skip)\b",s):
            patch["must"] = mentioned_rides(s)
    if "day" in facts and not re.search(r"not today|not tomorrow|instead of",s):
        patch["day"] = facts["day"]
    if re.search(r"\b(?:don't|do not|never) (?:want to (?:go on |ride |visit )?|ride |visit )",s) and len(mentioned_rides(s)) == 1:
        patch["exclude"] = mentioned_rides(s)
        patch.pop("must", None)
        patch.pop("replace", None)
    if facts.get("child"):
        patch["child"] = True
    if "age" in facts and len(re.findall(r"\b\d+[ -]year",s)) <= 1:
        patch["age"] = facts["age"]
    if "height" in facts and not re.search(r"\band\b.{0,10}\d+ ?cm", s):
        patch["height"] = facts["height"]
    if patch.get("must") and chat["pending"] != "preference" and not re.search(r"\b(again|repeat|twice|times|more|another)\b",s):
        patch["must"] = list(dict.fromkeys(patch["must"]))
    if not chat["draft"] and "duration" not in facts and not re.search(r"half|quarter|until|between|from|hour|hrs?|minutes?|(?:\d\s*(?:-|to)\s*\d)", s):
        patch.pop("duration", None)
    return patch


def simple_edit(text, chat):
    s = normal(text)
    ids = mentioned_rides(s)
    previous = chat["subject"]
    if re.fullmatch(r"(?:actually[, ]*)?(?:forget everything[., ]*)?(?:let's )?(?:start (?:over|again)|reset|new chat|forget everything)",s):
        return "reset", {}
    if re.fullmatch(r"(?:please )?(?:save|store|bookmark|keep) (?:it|this|my|the)(?: trip| itinerary| plan| route)?(?: for me| please)?",s):
        return "save", {}
    if re.fullmatch(r"(?:sounds (?:good|nice|interesting)[., ]*)?(?:please )?(?:add|include|put) (?:it|that|both|them)(?: to my (?:plan|itinerary)| in)?",s):
        if not previous or (len(previous)>1 and not re.search(r"\b(both|them)\b",s)):
            return "unclear", {}
        return "plan", {"must":previous}
    if ids and re.fullmatch(r"(?:actually[, ]*)?(?:i )?(?:only|just) (?:want to )?(?:ride|visit|go on) [\w '’.-]+",s) and not re.search(r"\b(?:twice|if|once|then|after|before|except|without|from|at|on \d|hours?|minutes?|not|tomorrow|today|save|instead|skip|avoid)\b",s):
        if set(ids).issubset(chat["draft"].get("must", [])):
            return "plan", {"must":ids, "replace":True, "only":True}
    if ids and re.fullmatch(r"(?:actually[, ]*)?(?:i )?(?:don't|do not|never) (?:want to |wish to )?(?:go on |ride |visit )?[\w '’.-]+",s) and not re.search(r"\b(?:just|only|but|except|instead|then|add|after|before|tomorrow|today|hours?|minutes?|at|from|save)\b",s) and not explicit_fields(s):
        return "plan", {"exclude":ids}
    if ids and re.fullmatch(r"(?:please )?(?:forget(?: about)?|remove|drop|skip|leave out) [\w '’.-]+",s) and not re.search(r"\b(add|instead|then|but|replace|save)\b",s):
        return "plan", {"exclude":ids}
    if ids and re.search(r"\b(?:avoid|skip|no|exclude|hate|don't like) (?:all |any )?water rides?\b",s) and not re.search(r"except|only|replace|without|not |don't want|if |already|near|instead|save",s) and "must" in s:
        return "plan", {**explicit_fields(s), "water_free":True, "must":ids}
    if chat["draft"].get("only") and len(set(chat["draft"].get("must", []))) == 1 and re.fullmatch(
            r"(?:please )?(?:do|ride|visit) (?:it|that) twice(?: instead| please)?",s):
        return "plan", {"must":chat["draft"]["must"][:1]*2, "replace":True, "only":True}
    if chat["draft"].get("child") and not ids and re.fullmatch(
            r"(?:what if |replan (?:with )?|suppose )?(?:she |he |her |him |my child |they )?(?:goes |rides |riding |travels )?(?:alone|unaccompanied|on (?:her|his|their) own|without (?:an? )?adult)",s):
        return "plan", {"alone":True}
    if chat["pending"] == "child":
        facts = explicit_fields(text)
        if not facts.get("age"):
            number = re.fullmatch(r"(?:(?:she|he)(?:'s| is) )?(\d{1,2}|"+"|".join(WORDS)+")",s)
            if number:
                facts["age"] = int(number[1]) if number[1].isdigit() else WORDS.index(number[1])
        if "age" in facts or "height" in facts:
            return "plan", facts
    return "", {}


def recover(text, chat):
    """Use only unambiguous fields for a limited local fallback."""
    s = normal(text)
    ids = mentioned_rides(s)
    fields = explicit_fields(s)
    if re.search(r"\b(wait|queue|line|queuing)\b", s) and not re.search("itinerary|route",s):
        return "wait", dict(rides=ids, day=fields.get("day",""), start=fields.get("start",""),
                            best=bool(re.search("best time|shortest",s)))
    if re.search(r"\b(what is|what's|where|describe|how tall|how old|how fast|about the|tell me about)\b",s) and not re.search(r"\b(plan|itinerary|route)\b",s):
        return "information", {}
    if re.search(r"\b(?:don't|avoid|not|except|replace|instead|without|no water|only if|unless|rather than)\b",s):
        return "unclear", {}
    if re.search(r"\b(?:near|next to|currently at|already|ridden|completed|if possible|optional|might)\b",s):
        return "unclear", {}
    if re.search(PLAN,s) or fields or chat["pending"]:
        if ids:
            fields["must"] = ids
        if "twice" in s and len(ids)==1:
            fields["must"] = ids*2
        if "all 35" in s:
            fields.update(count=35,choose=True)
        if not fields:
            return "unclear", {}
        return "plan", validate_patch(s, fields, chat)
    return "unclear", {}
