from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app import db

from .errors import ApiError

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str


@router.get("")
async def get_chat() -> dict:
    with db.get_conn() as conn:
        messages = db.get_recent_chat_messages(conn, limit=50)
    return {"messages": messages}


@router.post("")
async def post_chat(body: ChatRequest, request: Request) -> dict:
    text = body.message.strip()
    if not text:
        raise ApiError("EMPTY_MESSAGE", "Message must not be empty")
    from app.llm import handle_chat  # imported lazily: owned by the llm engineer

    message = await handle_chat(
        text, request.app.state.price_cache, request.app.state.market_source
    )
    return {"message": message}
