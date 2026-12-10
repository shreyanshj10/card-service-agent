"""Customer-facing endpoints."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from card_agent.agent.agent import Turn
from card_agent.api.schemas import ChatRequest
from card_agent.container import Container
from card_agent.domain.errors import ConversationMismatch, CustomerNotFound
from card_agent.domain.models import AgentResponse

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["chat"])
_running: set[asyncio.Task] = set()


@router.post("/chat")
async def chat(body: ChatRequest, request: Request) -> AgentResponse:
    container: Container = request.app.state.container
    turn = _turn(body, container)
    try:
        return await container.agent.handle(turn)
    except (CustomerNotFound, ConversationMismatch) as error:
        raise _http_error(error) from error


@router.post("/chat/stream")
async def chat_stream(body: ChatRequest, request: Request) -> StreamingResponse:
    """Server-sent events: stages while working, then verified statements, then the response.

    Model tokens are not streamed. A token on screen cannot be taken back, and a claim is only
    known to be supported once the whole statement has been checked.
    """
    container: Container = request.app.state.container
    turn = _turn(body, container)
    queue: asyncio.Queue[dict | None] = asyncio.Queue()

    async def work() -> None:
        try:
            response = await container.agent.handle(turn, queue.put_nowait)
            queue.put_nowait({"type": "response", "response": response.model_dump(mode="json")})
        except (CustomerNotFound, ConversationMismatch) as error:
            queue.put_nowait({"type": "rejected", "error": error})
        except Exception:
            log.exception("Unhandled error while answering")
            message = "Something went wrong on our side. Nothing on the account has changed."
            queue.put_nowait({"type": "error", "message": message})
        finally:
            queue.put_nowait(None)

    # A separate task, so that a customer closing the tab does not cancel a half-raised request.
    task = asyncio.create_task(work())
    _running.add(task)
    task.add_done_callback(_running.discard)

    first = await queue.get()
    if first and first["type"] == "rejected":
        raise _http_error(first["error"])

    async def events() -> AsyncIterator[str]:
        event = first
        while event is not None:
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            event = await queue.get()

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )


def _turn(body: ChatRequest, container: Container) -> Turn:
    if body.simulations and not container.settings.demo_mode:
        raise HTTPException(403, "Simulations are only available in demo mode.")
    return Turn(body.customer_id, body.message, body.conversation_id, frozenset(body.simulations))


def _http_error(error: Exception) -> HTTPException:
    if isinstance(error, CustomerNotFound):
        return HTTPException(404, "Unknown customer.")
    return HTTPException(409, "This conversation belongs to another customer.")
