import json

import pytest
from fastapi.testclient import TestClient

from card_agent.api.app import create_app
from card_agent.container import build_container
from conftest import ScriptedClaude, says

FX = says("answer", ("The markup is 3.5%.", [("POL-FEE-007#1", "Foreign currency markup | 3.5%")]))


@pytest.fixture
def make_client(settings, tmp_path):
    def make(*replies, **changes):
        options = settings.model_copy(update={"var_dir": tmp_path} | changes)
        container = build_container(options, client=ScriptedClaude(*replies), embedder=None)
        return TestClient(create_app(container))

    return make


def ask(client, path="/api/chat", **body):
    return client.post(path, json={"customer_id": "CUST-2007", "message": "Markup?"} | body)


def test_chat_returns_the_structured_response(make_client):
    body = ask(make_client(FX)).json()
    assert body["outcome"] == "answer"
    assert body["statements"][0]["citations"][0]["source_id"] == "POL-FEE-007#1"


def test_stream_sends_stages_then_statements_then_the_response(make_client):
    response = ask(make_client(FX), "/api/chat/stream")
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [
        json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")
    ]
    kinds = [e["type"] for e in events]
    assert kinds[0] == "stage" and kinds[-2:] == ["statement", "response"]


def test_stream_reports_an_unexpected_failure_instead_of_hanging(make_client):
    response = ask(make_client(), "/api/chat/stream")  # no scripted reply: IndexError inside
    assert '"type": "error"' in response.text
    assert "IndexError" not in response.text


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"message": "  "}, 422),
        ({"message": "x" * 2001}, 422),
        ({"customer_id": "CUST-9999"}, 404),
        ({"simulations": ["nonsense"]}, 422),
    ],
)
def test_bad_input(make_client, body, status):
    assert ask(make_client(), **body).status_code == status
    assert ask(make_client(), "/api/chat/stream", **body).status_code == status


def test_conversation_of_another_customer_is_refused(make_client):
    client = make_client(FX)
    conversation = ask(client).json()["conversation_id"]
    reply = ask(client, customer_id="CUST-2000", conversation_id=conversation)
    assert reply.status_code == 409


def test_staff_endpoints_and_simulations_are_off_outside_demo_mode(make_client):
    client = make_client(demo_mode=False)
    for path in ("/api/customers", "/api/traces", "/api/metrics", "/api/evaluations"):
        assert client.get(path).status_code == 404, path
    assert ask(client, simulations=["all_models_down"]).status_code == 403
    assert client.get("/api/health").status_code == 200


def test_traces_and_metrics(make_client):
    client = make_client(FX)
    trace_id = ask(client).json()["trace_id"]
    assert client.get("/api/traces").json()[0]["trace_id"] == trace_id
    assert client.get(f"/api/traces/{trace_id}").json()["spans"]
    assert client.get("/api/traces/nope").status_code == 404
    assert client.get("/api/metrics").json()["turns"] == 1


def test_works_without_an_api_key(settings, tmp_path):
    options = settings.model_copy(update={"var_dir": tmp_path, "anthropic_api_key": None})
    client = TestClient(create_app(build_container(options, embedder=None)))
    assert client.get("/api/health").json()["model_configured"] is False
    assert ask(client).json()["refusal_reason"] == "service_unavailable"
