from typing import Annotated

from pydantic import BaseModel, StringConstraints

from card_agent.simulation import Simulation


class ChatRequest(BaseModel):
    # Demo only. In production the customer comes from the authenticated session, not the body.
    customer_id: str
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    conversation_id: str | None = None
    simulations: list[Simulation] = []
