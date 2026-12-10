import anthropic
import httpx2
import pytest

from card_agent.domain.errors import ModelsUnavailable
from card_agent.llm.gateway import ModelGateway
from card_agent.observability.trace import Trace
from conftest import ScriptedClaude, says

MODELS = ["claude-opus-5-5", "claude-sonnet-5-5"]
OK = says("answer", ("Hello.", []))


def status_error(cls, code):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("failed", response=httpx2.Response(code, request=request), body=None)


def gateway(*replies):
    client = ScriptedClaude(*replies)
    return client, ModelGateway(client, MODELS, effort="low", max_tokens=100, max_concurrency=2)


async def ask(gw, trace=None, **options):
    return await gw.complete(
        trace or Trace(), system="s", messages=[], tools=[], schema={}, **options
    )


async def test_falls_back_then_skips_the_broken_model(caplog):
    client, gw = gateway(status_error(anthropic.InternalServerError, 529), OK, OK)
    await ask(gw)
    await ask(gw)
    assert [r["model"] for r in client.requests] == [MODELS[0], MODELS[1], MODELS[1]]


async def test_declined_reply_is_billed_and_falls_back():
    client, gw = gateway(says("answer", stop_reason="refusal"), OK)
    trace = Trace()
    await ask(gw, trace)
    exported = trace.export()
    assert exported["models"] == MODELS
    assert exported["errors"][0]["span"] == MODELS[0]
    opus = (100 * 4 + 50 * 20 + 1000 * 0.2) / 1e6
    sonnet = (100 * 2 + 50 * 10 + 1000 * 0.1) / 1e6
    assert exported["cost_usd"] == pytest.approx(opus + sonnet)


async def test_bad_key_does_not_try_other_models():
    client, gw = gateway(status_error(anthropic.AuthenticationError, 401))
    with pytest.raises(ModelsUnavailable):
        await ask(gw)
    assert len(client.requests) == 1


async def test_every_model_down():
    _, gw = gateway()
    with pytest.raises(ModelsUnavailable):
        await ask(gw, simulate_down=frozenset(MODELS))


def test_unpriced_model_is_rejected_at_startup():
    with pytest.raises(ValueError, match="claude-x"):
        ModelGateway(None, ["claude-x"], effort="low", max_tokens=1, max_concurrency=1)
