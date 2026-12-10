"""search_policy: lets the model rephrase when the first retrieval missed."""

from typing import Any

from card_agent.domain.models import Evidence
from card_agent.knowledge.retriever import SearchResult
from card_agent.simulation import Simulation
from card_agent.tools.base import Tool, ToolResult, TurnContext


class SearchPolicy(Tool):
    name = "search_policy"
    description = (
        "Search the bank's policy documents. Use it when the passages already supplied do not "
        "cover the question. Search in English, in the words a policy document would use."
    )
    input_schema = {"query": {"type": "string", "description": "What to look for."}}

    def __init__(self, top_k: int) -> None:
        self._top_k = top_k

    async def run(self, ctx: TurnContext, arguments: dict[str, Any]) -> ToolResult:
        query = arguments["query"]
        if Simulation.RETRIEVAL_MISS in ctx.simulations:
            result = SearchResult()
        else:
            result = ctx.retriever.search(query, self._top_k)
        ctx.searches.append((query, result))
        evidence = [
            Evidence(
                hit.passage.id,
                "policy",
                f"{hit.passage.title} ({hit.passage.doc_id}, v{hit.passage.version})",
                hit.passage.text,
                policy_refs=(hit.passage.doc_id,),
            )
            for hit in result.hits
        ]
        return ToolResult(evidence, message="" if evidence else "No policy passage matched.")
