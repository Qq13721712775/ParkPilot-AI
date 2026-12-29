"""FastAPI conversation endpoints with anonymous visitor sessions and saved snapshots."""
import os
from datetime import datetime, timezone
from threading import Lock
from weakref import WeakValueDictionary
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from .agent import Turn, new_chat
from .dialogue import display, update
from .park import Visit
from .summary import introduction

client = MongoClient(os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27017"),
                     serverSelectionTimeoutMS=2500, connect=False)
db = client[os.getenv("PARKPILOT_DB", "europa_park")]
locks = WeakValueDictionary()
locks_guard = Lock()


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, json_schema_extra={
        "example": {"text": "Plan and save my visit on 15 July 2027 from 10:00 for six hours. Only visit Voltron and Silver Star."}
    })
    text: str = Field("", max_length=1000)
    session_id: str | None = Field(None, pattern="^[0-9a-f]{32}$")
    request_id: str | None = Field(None, pattern="^[a-zA-Z0-9_-]{1,80}$")
    action: Literal["chat", "draft", "update", "save", "new"] = "chat"
    controls: dict = Field(default_factory=dict)
    summary: bool = False

    @model_validator(mode="after")
    def valid(self):
        if self.controls and self.action in ("new", "save"):
            raise ValueError("Apply changes before saving or starting a new chat.")
        if self.action == "chat" and not self.text:
            raise ValueError("Please provide a message.")
        if self.action != "chat" and self.text:
            raise ValueError("Send a message or a control action separately.")
        return self


def visitor(request, response):
    token = request.cookies.get("park_session")
    if not token or not isinstance(token, str) or len(token) != 64 or not token.isalnum():
        token = uuid4().hex + uuid4().hex
        response.set_cookie("park_session", token, httponly=True, samesite="strict",
                            secure=request.url.scheme == "https", max_age=2592000)
    return token


def store_trip(owner, sid, chat):
    key = {"owner": owner, "session_id": sid, "version": chat["version"]}
    document = {**key, "_id": chat["version"], "saved_at": datetime.now(timezone.utc),
                "preferences": display(Visit.model_validate(chat["draft"])),
                "itinerary": chat["itinerary"], "sources": chat.get("references", [])}
    db.saved_trips.update_one(key, {"$setOnInsert": document}, upsert=True)
    return document["_id"]


def handle(msg, owner, sid, search, lock):
    key = {"owner": owner, "session_id": sid}
    if msg.request_id:
        old = db.turns.find_one({"owner":owner, "request_id":msg.request_id})
        if old:
            if old["request"] != msg.model_dump():
                raise HTTPException(409, "Use a different request ID for a changed message.")
            return old["reply"]
    existing = db.chats.find_one(key)
    if not existing and msg.session_id and msg.action != "new":
        raise HTTPException(404, "Conversation not found.")
    chat = existing["state"] if existing else new_chat()
    if msg.controls:
        try:
            changes = msg.controls.copy()
            if "must" in changes:
                changes["replace"] = True
            chat["draft"] = update(Visit.model_validate(chat["draft"]), changes).model_dump(mode="json")
        except (TypeError, KeyError, ValueError):
            raise HTTPException(422, "Check the ride IDs, date, times and visit controls.") from None
        chat.update(dirty=True)
        if msg.action == "draft":
            chat.update(pending="", save_pending=False)
    text = msg.text or {"draft":"Edit preferences", "update":"Build itinerary",
                        "save":"Save trip", "new":"New chat"}[msg.action]
    turn = Turn(chat, text, search, lock, lambda state: store_trip(owner, sid, state))
    if msg.action == "new":
        turn.say("What would you like to do at Europa-Park?")
    elif msg.action == "draft":
        turn.say("Your changes are ready. Select Update itinerary to apply them.")
        turn.actions = ["Update itinerary"]
    elif msg.action == "save":
        turn.bookmark()
        if not turn.save:
            turn.say("Please build or update your itinerary before saving it.")
    elif msg.action == "update":
        turn.plan()
        if chat["save_pending"] and not chat["pending"]:
            turn.bookmark()
    else:
        turn.run()
    turn.commit_save()
    saved_id = turn.saved_id
    current = chat.get("itinerary") if ((turn.planned and turn.intent == "plan") or saved_id) and not chat["dirty"] else None
    extra = {}
    if msg.summary and current and turn.planned:
        extra.update(intro=introduction(current), narration="Local",
                     context_lines=[line for line in turn.lines if line != turn.description and not line.startswith("Trip saved.")])
    reply = dict(**extra, session_id=sid, answer="\n".join(turn.lines), tools_used=turn.trace,
                 agent_calls=turn.choice or [], recovery=turn.recovery, saved_trip_id=saved_id, pending=chat["pending"],
                 wait_request=chat["waiting"] if chat["last_kind"] == "wait" else None,
                 actions=turn.actions, preferences=display(Visit.model_validate(chat["draft"])),
                 needs_update=chat["dirty"], itinerary=current,
                 predictions=turn.forecasts, sources=list(turn.sources.values()))
    if msg.action != "draft":
        chat["recent"] = (chat["recent"] + [dict(user=text, answer=reply["answer"])])[-6:]
    if not existing or not chat.get("title"):
        chat["title"] = text[:110]
    now = datetime.now(timezone.utc)
    db.chats.update_one(key, {"$set": {"state":chat, "updated_at":now, "last":text, "title":chat["title"]}}, upsert=True)
    db.turns.insert_one({**key, "at":now, "request_id":msg.request_id, "request":msg.model_dump(), "reply":reply})
    return reply


def endpoints(search, lock):
    router = APIRouter(tags=["Agent"])

    @router.get("/health")
    def health():
        try:
            client.admin.command("ping")
        except PyMongoError:
            raise HTTPException(503, "History is unavailable.") from None
        return {"database":"ready", "agent_configured":bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"))}

    @router.post("/ask", operation_id="ask", summary="Ask ParkPilot or update a visit")
    def ask(msg: Message, request: Request, response: Response):
        """Keep the cookie and return the session ID for follow-ups. Omit it to start a new chat."""
        owner = visitor(request, response)
        sid = msg.session_id if msg.session_id and msg.action != "new" else uuid4().hex
        with locks_guard:
            guard = locks.setdefault(owner, Lock())
        if not guard.acquire(blocking=False):
            raise HTTPException(409, "A request is already in progress.")
        try:
            return handle(msg, owner, sid, search, lock)
        except HTTPException:
            raise
        except (ValueError, TypeError) as exc:
            if msg.action == "chat" and isinstance(exc, ValueError):
                raise HTTPException(422, "Check the date, time, rider details and selected attractions.") from None
            raise HTTPException(422, "Invalid visit details.") from None
        except PyMongoError:
            raise HTTPException(503, "Cannot verify the database operation. Check History before retrying.") from None
        except Exception as ex:
            # Do not log prompts, keys, connection strings or raw provider errors.
            print("Agent unavailable:", type(ex).__name__, type(ex.__cause__).__name__, flush=True)
            raise HTTPException(503, "I couldn't complete that request. Please check the visit details or retry.") from None
        finally:
            guard.release()

    @router.get("/history")
    def history(request: Request, response: Response):
        owner = visitor(request, response)
        recent = list(db.chats.find({"owner":owner}, {"_id":0,"session_id":1,"updated_at":1,"last":1,"title":1})
                      .sort("updated_at",-1).limit(100))
        saved = list(db.saved_trips.find({"owner":owner}, {"preferences":1,"saved_at":1,"session_id":1,"itinerary.date":1,"itinerary.start":1,
                                                                       "itinerary.stops.attraction":1})
                     .sort("saved_at",-1).limit(100))
        return dict(recent=recent, saved=saved)

    @router.get("/history/{kind}/{entry}")
    def reopen(kind: Literal["recent","saved"], entry: str, request: Request, response: Response):
        owner = visitor(request, response)
        if kind == "saved":
            doc = db.saved_trips.find_one({"owner":owner, "_id":entry}, {"owner":0})
        else:
            key = {"owner":owner, "session_id":entry}
            doc = db.chats.find_one(key, {"owner":0, "_id":0})
            if doc:
                doc["turns"] = list(db.turns.find(key, {"_id":0, "at":1,"request":1,"reply":1}).sort("at",1))
        if not doc:
            raise HTTPException(404, "Record not found.")
        return doc

    @router.delete("/history/{kind}/{entry}")
    def remove(kind: Literal["recent","saved"], entry: str, request: Request, response: Response):
        owner = visitor(request, response)
        if kind == "saved":
            result = db.saved_trips.delete_one({"owner":owner, "_id":entry})
        else:
            key = {"owner":owner, "session_id":entry}
            result = db.chats.delete_one(key)
            db.turns.delete_many(key)
        return {"removed":bool(result.deleted_count)}

    return router
