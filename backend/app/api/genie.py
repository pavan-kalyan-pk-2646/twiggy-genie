from __future__ import annotations

import json
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import Field, model_validator
from sqlalchemy import select

from ..agent import orchestrator
from ..agent.providers import describe_provider
from ..errors import not_found
from ..models import Conversation, ConversationMessage
from ..schemas import In
from ..services import orders
from .commerce import SSE_HEADERS
from .deps import CurrentUser, Db, agent_limit

router = APIRouter(prefix="/api/genie", tags=["genie"])


class ChatIn(In):
    message: Annotated[str, Field(max_length=1000)] = ""
    conversation_id: uuid.UUID | None = None
    confirm: Annotated[str, Field(max_length=64)] | None = Field(None, description="Set by the Confirm button to the confirmation id on screen.")

    popup: bool = Field(False, description="The client has a confirmation screen. A typed yes then opens it (a `review` event) and only `confirm` places the order.")

    @model_validator(mode="after")
    def _something(self):
        if not self.message.strip() and not self.confirm:
            raise ValueError("Say something to Genie")
        return self


@router.get("/status")
def status() -> dict:
    return describe_provider()


@router.post("/chat", dependencies=[Depends(agent_limit)])
def chat(body: ChatIn, user: CurrentUser):
    def stream():
        for event, data in orchestrator.run_turn(user.id, body.message.strip(), body.conversation_id, confirm=body.confirm, popup=body.popup):
            yield f"event: {event}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"
    return StreamingResponse(stream(), media_type="text/event-stream", headers=SSE_HEADERS)


def _mine(db, user, cid) -> Conversation:
    c = db.scalar(select(Conversation).where(Conversation.id == cid, Conversation.user_id == user.id))
    if c is None:
        raise not_found("Conversation")
    return c


@router.get("/conversations")
def conversations(user: CurrentUser, db: Db) -> list[dict]:
    rows = db.scalars(select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).limit(30))
    return [{"id": c.id, "title": c.title, "updated_at": c.updated_at} for c in rows]


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: uuid.UUID, user: CurrentUser, db: Db) -> dict:
    c = _mine(db, user, conversation_id)
    rows = db.scalars(select(ConversationMessage).where(ConversationMessage.conversation_id == c.id).order_by(ConversationMessage.seq))
    out = [{"id": m.id, "role": m.role, "content": m.content, "created_at": m.created_at, "trace": m.payload.get("trace", []),
            "cards": m.payload.get("cards", [])} for m in rows if m.role != "tool" and not m.payload.get("tool_calls")]
    # What became of each bill is read from the orders table, not guessed from its place in the chat.
    bills = [x for m in out for x in m["cards"] if x["type"] == "preview"]
    placed = orders.placed_from(db, user, [x["data"]["confirmation_id"] for x in bills])
    for x in bills:
        o = placed.get(x["data"]["confirmation_id"])
        x["order"] = {"order_id": str(o.id), "code": o.code} if o else None
    return {"id": c.id, "title": c.title, "messages": out}


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: uuid.UUID, user: CurrentUser, db: Db):
    db.delete(_mine(db, user, conversation_id))
