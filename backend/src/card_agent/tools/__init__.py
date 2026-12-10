"""Register tools here. Keep the order stable: tool definitions are part of the cached prompt."""

from card_agent.integrations.bank import BankTools
from card_agent.policy_checks import CHECKS
from card_agent.settings import Settings
from card_agent.tools.account_state import GetAccountState
from card_agent.tools.base import Tool, ToolResult, TurnContext
from card_agent.tools.search_policy import SearchPolicy
from card_agent.tools.service_request import RaiseServiceRequest


def build_tools(bank: BankTools, settings: Settings) -> list[Tool]:
    return [
        SearchPolicy(settings.retrieval_top_k),
        GetAccountState(bank, CHECKS, settings.account_attempts),
        RaiseServiceRequest(bank),
    ]


__all__ = ["Tool", "ToolResult", "TurnContext", "build_tools"]
