"""card-agent serve | ask | eval run | eval gate | eval retrieval"""

import argparse
import asyncio
import json
import sys

from card_agent.container import build_container
from card_agent.settings import Settings
from card_agent.simulation import Simulation


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to a legacy code page
    parser = argparse.ArgumentParser(prog="card-agent")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="run the API and the UI")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)

    ask = commands.add_parser("ask", help="ask one question")
    ask.add_argument("customer_id")
    ask.add_argument("question")
    ask.add_argument("--simulate", action="append", default=[], choices=list(Simulation))
    ask.add_argument("--trace", action="store_true", help="print the full trace")

    evaluate = commands.add_parser("eval", help="run or check the evaluation")
    evaluate.add_argument("action", choices=["run", "gate", "retrieval"])
    evaluate.add_argument("--case", action="append", help="run only this case; nothing is saved")

    args = parser.parse_args()
    {"serve": _serve, "ask": _ask, "eval": _eval}[args.command](args)


def _serve(args: argparse.Namespace) -> None:
    import uvicorn

    from card_agent.api.app import create_app

    uvicorn.run(create_app(), host=args.host, port=args.port)


def _ask(args: argparse.Namespace) -> None:
    from card_agent.agent.agent import Turn

    container = build_container()
    turn = Turn(args.customer_id, args.question, None, frozenset(map(Simulation, args.simulate)))
    response = asyncio.run(container.agent.handle(turn))
    trace = container.traces.get(response.trace_id) if args.trace else None
    print(json.dumps(trace or response.model_dump(mode="json"), ensure_ascii=False, indent=2))


def _eval(args: argparse.Namespace) -> None:
    from card_agent.evaluation import runner
    from card_agent.evaluation.cases import load_cases
    from card_agent.evaluation.gate import gate_failures

    # The random 1-in-12 timeout is switched off so that a run can be repeated. The timeout has
    # its own cases, which force it.
    settings = Settings().model_copy(update={"account_failure_rate": 0.0})
    if args.action == "gate":
        path = settings.evals_dir / "results" / "latest.json"
        if not path.exists():
            sys.exit("GATE FAILED\n- No results have been committed.")
        failures = gate_failures(json.loads(path.read_text(encoding="utf-8")), settings)
        if failures:
            sys.exit("GATE FAILED\n- " + "\n- ".join(failures))
        print("GATE PASSED")
        return

    container = build_container(settings)
    if args.action == "retrieval":
        cases = load_cases(settings.evals_dir / "cases.csv")
        print(json.dumps(runner.retrieval_report(container, cases), indent=2))
        return
    if not container.model_configured:
        sys.exit("Set ANTHROPIC_API_KEY in .env before running the evaluation.")
    report = asyncio.run(runner.run(container, set(args.case) if args.case else None))
    print(runner.to_markdown(report))
    if args.case:
        return
    runner.save(report, container)
    if report["gate_failures"]:
        sys.exit("GATE FAILED\n- " + "\n- ".join(report["gate_failures"]))


if __name__ == "__main__":
    main()
