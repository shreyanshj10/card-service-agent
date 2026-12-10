"""Short-term memory: the plain text of recent turns, bound to one customer."""

import uuid
from collections import OrderedDict

from card_agent.domain.errors import ConversationMismatch


class ConversationStore:
    # ponytail: in-process. Move to Redis, keyed by tenant and customer, for a second replica.
    def __init__(self, max_conversations: int = 1000, max_turns: int = 8) -> None:
        self._items: OrderedDict[str, tuple[str, list[dict]]] = OrderedDict()
        self._max_conversations = max_conversations
        self._max_messages = max_turns * 2

    def open(self, conversation_id: str | None, customer_id: str) -> tuple[str, list[dict]]:
        """Return the id and history. An unknown or expired id starts a new conversation."""
        if conversation_id in self._items:
            owner, messages = self._items[conversation_id]
            if owner != customer_id:
                raise ConversationMismatch(conversation_id)
            return conversation_id, list(messages)
        return f"conv_{uuid.uuid4().hex[:12]}", []

    def append(self, conversation_id: str, customer_id: str, question: str, answer: str) -> None:
        _, messages = self._items.pop(conversation_id, (customer_id, []))
        messages = [
            *messages,
            {"role": "user", "content": question},
            {"role": "assistant", "content": answer},
        ][-self._max_messages :]
        self._items[conversation_id] = (customer_id, messages)
        while len(self._items) > self._max_conversations:
            self._items.popitem(last=False)
