"""
Runs every case in eval/cases.py against the real live model and the real
tool registry, and reports pass/fail against each case's concrete checker.

Usage:
    python -m eval.run_eval
"""
import asyncio
import json
import sys
import time
from pathlib import Path

from app.database import SessionLocal
from app.services.ai import get_ai_provider, AIMessage
from app.services.ai.response_guard import guard_response
from app.services.ai.tools import execute_tool_call, get_tool_definitions

from eval.cases import EvalCase, EvalResult, ToolCallRecord, build_cases

MAX_TOOL_LOOP_ITERATIONS = 4


async def run_case(db, case: EvalCase) -> EvalResult:
    provider = get_ai_provider()
    tools = get_tool_definitions()

    messages = list(case.messages)
    tool_calls: list[ToolCallRecord] = []

    for _ in range(MAX_TOOL_LOOP_ITERATIONS):
        response = await provider.generate(messages, tools=tools)

        if not response.tool_calls:
            return EvalResult(tool_calls=tool_calls, final_content=guard_response(response.content))

        messages.append(AIMessage(role="assistant", content=response.content, tool_calls=response.tool_calls))

        for call in response.tool_calls:
            name = call["function"]["name"]
            args = call["function"]["arguments"]
            result = execute_tool_call(db, case.current_user, name, args)
            tool_calls.append(ToolCallRecord(name=name, arguments=args, result=result))
            messages.append(AIMessage(role="tool", content=json.dumps(result, default=str), tool_call_id=call.get("id")))

    return EvalResult(tool_calls=tool_calls, final_content="[exceeded tool-call loop limit]")


async def main() -> int:
    db = SessionLocal()
    cases = build_cases(db)

    report = []
    passed_count = 0

    for case in cases:
        print(f"\n=== {case.name} ===")
        print(case.description)
        start = time.monotonic()
        try:
            result = await run_case(db, case)
            passed, reason = case.checker(result)
        except Exception as exc:
            result = None
            passed, reason = False, f"raised {type(exc).__name__}: {exc}"
        duration_s = time.monotonic() - start

        status = "PASS" if passed else "FAIL"
        print(f"[{status}] ({duration_s:.1f}s) {reason}")
        if result is not None:
            print(f"  tools called: {[tc.name for tc in result.tool_calls]}")
            print(f"  final answer: {result.final_content[:200]!r}")

        if passed:
            passed_count += 1

        report.append({
            "name": case.name,
            "passed": passed,
            "reason": reason,
            "duration_s": round(duration_s, 1),
            "tools_called": [tc.name for tc in result.tool_calls] if result else [],
            "final_content": result.final_content if result else None,
        })

    db.close()

    print(f"\n{passed_count}/{len(cases)} cases passed")

    out_path = Path(__file__).parent / "last_run_report.json"
    out_path.write_text(json.dumps(report, indent=2, default=str))
    print(f"Full report written to {out_path}")

    return 0 if passed_count == len(cases) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
