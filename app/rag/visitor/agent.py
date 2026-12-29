"""Bind the Haystack tools to one visitor turn. No state is shared across chats."""
import json
import re
from datetime import datetime
from uuid import uuid4
from typing import Annotated, Literal

from haystack.components.agents import Agent
from haystack.components.generators.chat import FallbackChatGenerator
from haystack.dataclasses import ChatMessage
from haystack.tools import Tool, tool
from haystack_integrations.components.generators.google_genai import GoogleGenAIChatGenerator

from answer import MODELS, answer, context
from retrieve import mentioned_rides
from .dialogue import CATALOGUE, FIELDS, INSTRUCTIONS, check_window, display, missing, parse_clock, schema, short_reply, update
from .park import LOCAL, RIDES, Forecast, Visit, clock, name
from .planner import describe, optimise
from .catalogue import AREAS, catalogue_answer, direct_query
from .language import simple_edit, recover, validate_patch


def wants_save(text):
    s = text.lower().replace("’", "'")
    return bool(re.search(r"\b(?:(?:save|store|keep|bookmark) (?:(?:this|my|the|our|that) )?(?:plan|itinerary|trip|visit|route|it)\b|(?:save|bookmark)(?: this| that)?(?: please)?[.! ]*$|(?:plan|build|create|make)(?: it)? and save\b|add .* to (?:my )?saved\b)", s)
                and not re.search(r"\b(don't|do not|never|without|not|no need to|how (?:can|do) i|did you|is it)\b.{0,45}\b(save|store|bookmark|keep)\b", s))


def generators():
    return FallbackChatGenerator(chat_generators=[
        GoogleGenAIChatGenerator(model=m, generation_kwargs={"temperature": 0}, timeout=12, max_retries=0)
        for m in MODELS])


def new_chat():
    return dict(draft={}, pending="", subject=[], waiting={}, itinerary=None,
                dirty=False, last_kind="", save_pending=False, recent=[])


def source(doc):
    return dict(id=doc.id, title=doc.meta["title"], url=doc.meta["url"], passage=doc.content)


class Turn:
    def __init__(self, chat, text, search, lock, persist):
        self.chat = chat
        self.text = text.strip()
        self.search, self.lock = search, lock
        self.trace, self.lines, self.forecasts = [], [], []
        self.sources = {}
        self.cited = set()
        self.save = False
        self.persist = persist
        self.saved_id = None
        self.recovery = False
        self.planned = False
        self.description = ""
        self.called = set()
        self.actions = []
        self.intent = ""
        self.choice = None

    def say(self, text):
        if text and text not in self.lines:
            self.lines.append(text)
        return text

    def ask(self, prompt):
        key, question = prompt
        self.chat["pending"] = key
        self.actions = {"preference": ["Choose rides", "Maximise rides", "Recommend for me"],
                        "datetime": ["Tomorrow", "Park opening"], "day": ["Tomorrow"],
                        "start": ["Park opening"], "shift": ["Keep my departure", "Full duration"],
                        "duration": ["2 hours", "4 hours", "6 hours", "Full day"]}.get(key, [])
        return self.say(question)

    def evidence(self, ids):
        # Look up the exact per-ride Chroma records to avoid losing a ride to a top-k cut.
        ids = set(ids) - self.sources.keys()
        if not ids:
            return
        with self.lock:
            docs = [d for d in self.search.store.filter_documents() if d.id in ids]
        if {doc.id for doc in docs} != ids:
            raise ValueError("Missing park evidence.")
        self.sources.update({doc.id: source(doc) for doc in docs})
        if "search_park" not in self.trace:
            self.trace.append("search_park")

    def catalogue(self, group="all", area="", list_names=False):
        self.intent = "information"
        self.trace.append("ride_catalogue")
        if area and area.lower() not in AREAS:
            return self.say("Which themed area would you like me to check?")
        area = AREAS.get(area.lower(), "")
        self.chat["catalogue"] = dict(group=group, area=area, list_names=list_names)
        return self.say(catalogue_answer(self.chat, group, area, list_names))

    def lookup(self, question):
        query = direct_query(question, self.chat)
        if query:
            return self.catalogue(**query)
        if question in self.called:
            return "Already answered."
        self.called.add(question)
        self.trace.append("search_park")
        with self.lock:
            docs = context(self.search, question)
        try:
            text, cited, _ = answer(question, docs)
        except (RuntimeError, ValueError):
            self.recovery = True
            keys = mentioned_rides(question)
            cited = [d for d in docs if d.meta["ride_key"] in keys and d.meta["topic"] == "profile"][:4]
            if not cited:
                return self.say("I couldn't verify an answer in the park guides. Please try again later.")
            text = "I could only retrieve these related park notes.\n" + "\n".join(
                f"{d.content} [{d.id}]" for d in cited)
        self.sources.update({doc.id: source(doc) for doc in cited})
        self.cited.update(doc.id for doc in cited)
        subject = mentioned_rides(question) or [d.meta["ride_key"] for d in cited if d.meta["ride_key"]]
        if subject:
            self.chat["subject"] = list(dict.fromkeys(subject))
        self.intent = "information"
        return self.say(text)

    def check_rules(self, keys):
        # The numerical register and the cited evidence must agree before scheduling.
        self.evidence([f"ride-{key}-{topic}" for key in keys for topic in ("requirements","season")])
        for key in keys:
            record = RIDES[key]
            limits = self.sources[f"ride-{key}-requirements"]
            season = self.sources[f"ride-{key}-season"]
            if any(doc["url"] != record["official_en"] for doc in (limits, season)):
                raise ValueError("Source mismatch.")
            for column, unit in (("min_age_years","years"),("min_height_cm","cm"),("max_height_cm","cm"),
                                 ("adult_if_under_age","years"),("adult_if_under_cm","cm")):
                value = record[column]
                if value and f"{value} {unit}" not in limits["passage"]:
                    raise ValueError("Check the published ride limits.")
            if ("only lists summer and Halloween" in season["passage"]) != (record["season_group"] == "seasonal"):
                raise ValueError("Check the operating season.")

    def forecast(self, v, ids, times=None):
        f = Forecast(v.day, ids, times)
        self.trace.append("predict_wait")
        return f

    def waits(self, rides=None, day="", start="", times=None, best=False):
        if "wait" in self.called:
            return "Already checked."
        self.called.add("wait")
        self.intent = "wait"
        c = self.chat
        if c["pending"] and c["last_kind"] == "plan":
            c["resume_plan"] = c["pending"]
        previous = c.get("waiting") or {}
        draft = c["draft"]
        ids = rides or previous.get("must") or c["subject"] or draft.get("must", [])
        params = {"must": ids, "day": day or previous.get("day") or draft.get("day"),
                  "start": start or previous.get("start") or draft.get("start")}
        if times:
            params["start"] = times[0]
        if best:
            params["start"] = "opening"
        v = update(Visit(), params)
        c["waiting"] = display(v)
        c["subject"] = v.must
        prompt = missing(v, "wait")
        if prompt:
            c["last_kind"] = "wait"
            return self.ask(prompt)
        ts = [parse_clock(t) for t in times] if times else [v.start]
        f = self.forecast(v, v.must, None if best or v.at_opening else ts)
        resume = c.pop("resume_plan", "")
        c.update(pending=resume, last_kind="plan" if resume else "wait")
        if f.opens is None:
            return self.say(f.label())
        lines = [f.label()]
        for k in v.must:
            slots = [f.opens] if v.at_opening else ts
            if best:
                valid = [(f.get(k, t)[0], t) for t in f.times if f.get(k, t)[0] is not None]
                slots = [min(valid)[1] if valid else f.opens]
            for t in slots:
                val, status = f.get(k, t)
                row = dict(ride_id=k, attraction=name(k), arrival=clock(t), slot=clock(t//10*10),
                           estimated_wait_minutes=val, status=status)
                self.forecasts.append(row)
                value = f"about {val:g} min" if val is not None else status
                lines.append(f"{name(k)} at {clock(t)} — {value}.")
                if status == "Outside water ride season":
                    self.evidence([f"ride-{k}-season"])
                elif k == 25 and val is None:
                    self.evidence(["mir-retirement"])
        lines.append("These are estimated posted waits in ten-minute intervals, subject to actual operation.")
        return self.say("\n".join(lines))

    def plan(self, **patch):
        if self.planned:
            return "The current request was already processed."
        self.intent = "plan"
        c = self.chat
        if patch:
            patch = validate_patch(self.text, patch, c)
        v = update(Visit.model_validate(c["draft"]), patch)
        self.planned = True
        c.pop("resume_plan", None)
        c.update(draft=v.model_dump(mode="json"), dirty=True, last_kind="plan", waiting={}, pending="")
        if patch.get("must"):
            c["subject"] = patch["must"]
        prompt = missing(v, "plan")
        if prompt:
            return self.ask(prompt)
        requested = v.must + v.optional
        keys = list(RIDES) if not v.only else list(dict.fromkeys(requested))
        self.check_rules(keys)
        f = self.forecast(v, keys)
        prompt = check_window(v, f)
        if prompt:
            self.sources = {k:d for k,d in self.sources.items() if k in self.cited}
            return self.ask(prompt)
        self.trace.append("plan_itinerary")
        plan, omitted = optimise(v, f)
        refs = []
        if plan:
            for stop in plan["stops"]:
                k = stop["ride_id"]
                stop["reference"] = f"ride-{k}-profile"
                refs.append(stop["reference"])
                if v.child or v.height is not None:
                    refs.append(f"ride-{k}-requirements")
                self.forecasts.append({key: stop[key] for key in ("ride_id","arrival","slot","predicted_wait")})
        if any(item["ride_id"] == 25 for item in omitted):
            refs.append("mir-retirement")
        self.evidence(refs)
        refs.extend(f"ride-{k}-{t}" for k in requested for t in ("requirements","season"))
        refs.extend(self.cited)
        self.sources = {key:doc for key,doc in self.sources.items()
                        if key in refs or not key.startswith("ride-") or f"[{key}]" in " ".join(self.lines)}
        c.update(itinerary=plan, dirty=False)
        if plan:
            c["version"] = uuid4().hex
            c["references"] = list(self.sources.values())
            self.actions = ["View itinerary", "Preview route", "Save trip"]
        self.description = describe(plan, omitted, v, f)
        return self.say(self.description)

    def bookmark(self):
        if self.chat["dirty"] or not self.chat.get("itinerary"):
            return "Complete the route before saving."
        if not (wants_save(self.text) or self.chat["save_pending"]):
            return "Ask the visitor whether to save first."
        self.save = True
        return "Save requested. Confirm only after the database write."

    def commit_save(self):
        """Write the final verified version once, after all tool calls in this turn."""
        if self.save and not self.chat["dirty"] and self.chat["itinerary"]:
            self.saved_id = self.persist(self.chat)
            self.trace.append("save_trip")
            self.chat["save_pending"] = False
            self.say("Trip saved. You can reopen it in History under Saved.")

    def reset(self):
        self.chat.clear()
        self.chat.update(new_chat())
        self.intent = "reset"
        return self.say("Let's start a new visit. Your saved trips are unchanged.")

    def tools(self):
        @tool
        def ride_catalogue(group: Annotated[Literal["all", "coasters", "water", "seasonal", "trip"],
                                            "Ride group or existing trip"] = "all",
                           area: Annotated[str, "Exact themed area if requested"] = "",
                           list_names: Annotated[bool, "Include names when requested"] = False) -> str:
            """Count or list registered rides or existing stops. Never predicts availability or edits a trip."""
            return self.catalogue(group, area, list_names)

        @tool
        def search_park(question: Annotated[str, "Complete factual question with ride names"]) -> str:
            """Look up official visitor information, restrictions or services. Does not change the trip."""
            return self.lookup(question)

        @tool
        def predict_wait(rides: Annotated[list[int], "Attraction IDs in question order"],
                         day: Annotated[str, "ISO date or tomorrow"] = "",
                         start: Annotated[str, "HH:MM or opening"] = "",
                         times: Annotated[list[str], "Several arrival times, HH:MM"] = [],
                         best: Annotated[bool, "Find the lowest estimate across the day"] = False) -> str:
            """Call the Task 2b API for wait enquiries. No route changes."""
            return self.waits(rides, day, start, times, best)

        @tool
        def save_trip() -> str:
            """Request a MongoDB bookmark of the current complete trip on explicit instruction."""
            return self.bookmark()

        @tool
        def start_again() -> str:
            """Reset the active plan and preferences. Never delete saved trips."""
            return self.reset()

        @tool
        def clarify(message: Annotated[str, "Short English clarification or greeting"]) -> str:
            """Ask about real ambiguity, greet a visitor or explain the scope. No unverified park facts."""
            self.intent = "clarify"
            return self.say(message)

        planning = Tool(name="plan_itinerary", description="Create or edit a visit using ride rules and wait predictions. "
                        "Accepts incomplete plans and follow-up replies. Include all changed details in ONE call.",
                        parameters={"type":"object", "properties":{k:schema(k) for k in FIELDS}},
                        function=self.plan)
        return [search_park, ride_catalogue, predict_wait, planning, save_trip, start_again, clarify]

    def run(self):
        c = self.chat
        query = direct_query(self.text, c)
        if query:
            self.catalogue(**query)
            return
        c.pop("catalogue", None)
        v = Visit.model_validate(c["draft"])
        short = short_reply(self.text, v, c["pending"])
        edit, fields = simple_edit(self.text, c)
        if re.search(r"\b(?:don't|do not|never|no need to) (?:save|store|bookmark)\b", self.text.lower().replace("’","'")):
            c["save_pending"] = False
        reply = self.text.lower().strip(" .!?")
        if c["pending"] == "origin" and mentioned_rides(reply) and len(mentioned_rides(reply)) == 1 and len(reply.split()) <= 5:
            self.plan(origin=mentioned_rides(reply)[0])
        elif c.get("itinerary") and re.search(r"\b(?:start(?:ing)?|begin(?:ning)?) (?:somewhere else|elsewhere|from another location)\b",reply):
            c["last_kind"] = "plan"
            self.ask(("origin", "Walking and queue times depend on where you begin. Which attraction will you start near?"))
        elif not self.text.strip(" .!?") or reply in {"hi", "hey", "hello", "help"}:
            self.say("I can answer Europa-Park questions, check estimated waits or plan a visit. What would you like to do?")
        elif v.morning and c.get("itinerary") and c["itinerary"]["omitted"] and reply in ("yes", "yes please", "extend it"):
            self.plan(morning=False)
        elif c["pending"] == "start" and v.start is not None and reply in {"yes", "yes please"}:
            self.plan(start="opening")
        elif c["pending"] == "preference" and self.text.lower().strip(" .!") in {"yes","yes please","choose rides"}:
            self.ask(("rides", "Which attractions would you like me to include?"))
        elif c["pending"] == "child" and short is not None:
            self.plan(**short)
        elif edit:
            self.apply(edit, fields)
        elif short is not None:
            if c["last_kind"] == "wait":
                self.waits(**short)
            else:
                self.plan(**short)
        else:
            try:
                self.run_agent(v)
            except Exception:
                if not self.lines:
                    if self.planned or self.called:
                        raise
                    self.recovery = True
                    self.apply(*recover(self.text, c))
        if self.intent == "plan" and c["pending"]:
            c["save_pending"] = c["save_pending"] or wants_save(self.text)
        if self.intent == "plan" and not c["pending"] and (wants_save(self.text) or c["save_pending"]):
            self.bookmark()
        if self.save and not c["itinerary"]:
            self.save = False
        if not self.lines and not self.save:
            self.say("Please build or update your itinerary before saving it.")
        if self.planned and not c["pending"]:
            c["save_pending"] = False

    def apply(self, edit, fields):
        if edit == "reset":
            return self.reset()
        if edit == "save":
            return self.bookmark()
        if edit == "plan":
            return self.plan(**fields)
        if edit == "wait":
            return self.waits(**fields)
        if edit == "information":
            return self.lookup(self.text)
        if self.recovery:
            return self.say("I couldn't verify all the details. Your plan is unchanged. Please use the visit controls or try again.")
        return self.say("Which attraction do you mean?")

    def run_agent(self, v):
        c = self.chat
        state = dict(local_time=datetime.now(LOCAL).isoformat(timespec="minutes"), draft=display(v),
                     pending=c["pending"], last_kind=c["last_kind"], last_ride_ids=c["subject"],
                     last_wait_query=c["waiting"], current_stops=[s["ride_id"] for s in
                         (c["itinerary"] or {}).get("stops", [])])
        messages = []
        for item in c["recent"][-4:]:
            messages += [ChatMessage.from_user(item["user"]), ChatMessage.from_assistant(item["answer"][:450])]
        messages.append(ChatMessage.from_user("Current visit context: " + json.dumps(state) +
                                              "\nLatest visitor message: " + self.text))
        tools = self.tools()
        kwargs = dict(chat_generator=generators(), tools=tools, system_prompt=INSTRUCTIONS +
                      "\nUse ride_catalogue for counts and lists from ParkPilot or an existing itinerary. "
                      "Never use it for daily operation, restrictions or how many rides fit in a time budget. "
                      "Themed areas: " + ", ".join(AREAS.values()) + "\nAttraction IDs: " + CATALOGUE, max_agent_steps=5, tool_concurrency_limit=1,
                      raise_on_tool_invocation_failure=True)
        # Only tool outputs may supply facts. A save can require a second tool-calling step.
        exits = ["text", "clarify", "start_again", "save_trip"]
        if not wants_save(self.text):
            exits.extend(["plan_itinerary", "predict_wait", "search_park", "ride_catalogue"])
        result = Agent(**kwargs, exit_conditions=exits).run(messages=messages)
        self.choice = [call.tool_name for msg in result["messages"] for call in msg.tool_calls]
        if not self.choice and not self.lines:
            self.recovery = True
            self.apply(*recover(self.text, c))
