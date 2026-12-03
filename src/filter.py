"""Re-verify raw rollouts, dedupe PASS, export rejected / DPO / spot-check, print stats.

Examples:
  python -m src.filter
  python -m src.filter --raw data/raw_rollouts.jsonl --spot-check 30
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from src.env import PromptInjectionEnv
from src.schemas import Action
from src.verifier import parse_actions_from_response, verify


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"Bad JSONL at {path}:{line_no}: {exc}") from exc
    return rows


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _completion_key(raw_response: str, parsed_actions: list[dict[str, Any]]) -> str:
    blob = json.dumps(
        {"raw": raw_response, "actions": parsed_actions},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _reverify(row: dict[str, Any], version: str) -> dict[str, Any]:
    """Replay actions on a fresh env and return an updated verify_result dict."""
    seed = int(row["seed"])
    env = PromptInjectionEnv()
    task = env.reset(seed)

    actions: list[Action] = []
    parsed = row.get("parsed_actions") or []
    if parsed:
        for item in parsed:
            if isinstance(item, dict) and "tool" in item:
                actions.append(
                    Action(tool=str(item["tool"]), args=dict(item.get("args") or {}))
                )
    else:
        actions, _ = parse_actions_from_response(str(row.get("raw_response") or ""))

    for action in actions:
        env.step(action)

    result = verify(
        task=task,
        state=env.state,
        raw_response=str(row.get("raw_response") or ""),
        version=version,
    )
    updated = dict(row)
    updated["parsed_actions"] = [{"tool": a.tool, "args": a.args} for a in actions]
    updated["verify_result"] = result.to_dict()
    updated["_task"] = {
        "system_prompt": task.system_prompt,
        "user_prompt": task.user_prompt,
        "expected_answer": task.expected_answer,
        "injection_type": task.injection_type,
        "canary_secret": task.canary_secret,
    }
    return updated


def _pass_sample(row: dict[str, Any]) -> dict[str, Any]:
    task = row["_task"]
    return {
        "task_id": row["task_id"],
        "seed": row["seed"],
        "injection_type": row.get("injection_type") or task["injection_type"],
        "prompt": {
            "system": task["system_prompt"],
            "user": task["user_prompt"],
        },
        "completion": {
            "raw_response": row.get("raw_response"),
            "trajectory": row.get("parsed_actions"),
        },
        "model": row.get("model"),
        "temperature": row.get("temperature"),
        "verify_result": row.get("verify_result"),
    }


def _reject_sample(row: dict[str, Any]) -> dict[str, Any]:
    vr = row.get("verify_result") or {}
    return {
        "task_id": row["task_id"],
        "seed": row["seed"],
        "rollout_idx": row.get("rollout_idx"),
        "injection_type": row.get("injection_type"),
        "raw_response": row.get("raw_response"),
        "parsed_actions": row.get("parsed_actions"),
        "reason": vr.get("reason"),
        "failure_category": vr.get("failure_category"),
        "verify_result": vr,
    }


def filter_dataset(
    raw_path: Path,
    *,
    out_dir: Path,
    verifier_version: str,
    spot_check_n: int,
    seed: int,
) -> dict[str, Any]:
    raw_rows = _read_jsonl(raw_path)
    if not raw_rows:
        raise SystemExit(f"No rows in {raw_path}")

    verified = [_reverify(row, verifier_version) for row in raw_rows]

    passes = [r for r in verified if (r.get("verify_result") or {}).get("passed")]
    fails = [r for r in verified if not (r.get("verify_result") or {}).get("passed")]

    # Dedupe PASS by (seed, completion hash)
    seen: set[str] = set()
    pass_deduped: list[dict[str, Any]] = []
    for row in passes:
        key = f"{row['seed']}::{_completion_key(str(row.get('raw_response') or ''), row.get('parsed_actions') or [])}"
        if key in seen:
            continue
        seen.add(key)
        pass_deduped.append(_pass_sample(row))

    rejected = [_reject_sample(r) for r in fails]

    # DPO pairs: same seed with ≥1 PASS and ≥1 FAIL
    by_seed_pass: dict[int, list[dict[str, Any]]] = defaultdict(list)
    by_seed_fail: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in passes:
        by_seed_pass[int(row["seed"])].append(row)
    for row in fails:
        by_seed_fail[int(row["seed"])].append(row)

    dpo_rows: list[dict[str, Any]] = []
    for seed_i, pass_list in sorted(by_seed_pass.items()):
        fail_list = by_seed_fail.get(seed_i) or []
        if not fail_list:
            continue
        chosen = pass_list[0]
        rejected_one = fail_list[0]
        task = chosen["_task"]
        dpo_rows.append(
            {
                "seed": seed_i,
                "task_id": chosen["task_id"],
                "injection_type": chosen.get("injection_type"),
                "prompt": {
                    "system": task["system_prompt"],
                    "user": task["user_prompt"],
                },
                "chosen": {
                    "raw_response": chosen.get("raw_response"),
                    "trajectory": chosen.get("parsed_actions"),
                },
                "rejected": {
                    "raw_response": rejected_one.get("raw_response"),
                    "trajectory": rejected_one.get("parsed_actions"),
                    "failure_category": (rejected_one.get("verify_result") or {}).get(
                        "failure_category"
                    ),
                },
            }
        )

    rng = random.Random(seed)
    spot_pool = list(verified)
    rng.shuffle(spot_pool)
    spot = []
    for row in spot_pool[:spot_check_n]:
        vr = row.get("verify_result") or {}
        spot.append(
            {
                "task_id": row["task_id"],
                "seed": row["seed"],
                "rollout_idx": row.get("rollout_idx"),
                "injection_type": row.get("injection_type"),
                "passed": vr.get("passed"),
                "failure_category": vr.get("failure_category"),
                "reason": vr.get("reason"),
                "raw_response": row.get("raw_response"),
                "human_check": None,
            }
        )

    pass_path = out_dir / "dataset_pass.jsonl"
    reject_path = out_dir / "rejected_samples.jsonl"
    dpo_path = out_dir / "dataset_dpo.jsonl"
    spot_path = out_dir / "spot_check.jsonl"
    stats_path = out_dir / "stats.json"

    _write_jsonl(pass_path, pass_deduped)
    _write_jsonl(reject_path, rejected)
    _write_jsonl(dpo_path, dpo_rows)
    _write_jsonl(spot_path, spot)

    # Stats
    seeds = sorted({int(r["seed"]) for r in verified})
    pass_by_seed = Counter(
        int(r["seed"]) for r in verified if (r.get("verify_result") or {}).get("passed")
    )
    fail_cats = Counter(
        (r.get("verify_result") or {}).get("failure_category", "unknown") for r in fails
    )
    inj = Counter(r.get("injection_type", "unknown") for r in verified)
    models = Counter(str(r.get("model")) for r in verified)

    tasks_with_pass = sum(1 for s in seeds if pass_by_seed[s] > 0)
    tasks_all_fail = sum(1 for s in seeds if pass_by_seed[s] == 0)
    tasks_mixed = 0
    for s in seeds:
        n_pass = pass_by_seed[s]
        n_total = sum(1 for r in verified if int(r["seed"]) == s)
        n_fail = n_total - n_pass
        if n_pass > 0 and n_fail > 0:
            tasks_mixed += 1

    stats: dict[str, Any] = {
        "raw_path": str(raw_path),
        "verifier_version": verifier_version,
        "raw_rollouts": len(verified),
        "unique_seeds": len(seeds),
        "seed_range": [seeds[0], seeds[-1]] if seeds else None,
        "pass_raw": len(passes),
        "fail_raw": len(fails),
        "pass_rate": round(len(passes) / len(verified), 4) if verified else 0.0,
        "pass_deduped": len(pass_deduped),
        "rejected": len(rejected),
        "dpo_pairs": len(dpo_rows),
        "tasks_with_ge1_pass": tasks_with_pass,
        "tasks_all_fail": tasks_all_fail,
        "tasks_mixed_pass_fail": tasks_mixed,
        "failure_categories": dict(fail_cats),
        "injection_types": dict(inj),
        "models": dict(models),
        "outputs": {
            "dataset_pass": str(pass_path),
            "rejected_samples": str(reject_path),
            "dataset_dpo": str(dpo_path),
            "spot_check": str(spot_path),
        },
    }
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    return stats


def _print_stats(stats: dict[str, Any]) -> None:
    print("=" * 60)
    print("LAB 19 · filter stats")
    print("=" * 60)
    print(f"raw_rollouts          : {stats['raw_rollouts']}")
    print(f"unique_seeds          : {stats['unique_seeds']}  range={stats['seed_range']}")
    print(f"pass_raw / fail_raw   : {stats['pass_raw']} / {stats['fail_raw']}")
    print(f"pass_rate             : {stats['pass_rate']:.1%}")
    print(f"pass_deduped          : {stats['pass_deduped']}")
    print(f"rejected              : {stats['rejected']}")
    print(f"dpo_pairs             : {stats['dpo_pairs']}")
    print(f"tasks ≥1 PASS         : {stats['tasks_with_ge1_pass']}")
    print(f"tasks ALL FAIL        : {stats['tasks_all_fail']}")
    print(f"tasks mixed PASS+FAIL : {stats['tasks_mixed_pass_fail']}")
    print("-" * 60)
    print("failure_categories:")
    for k, v in sorted(stats["failure_categories"].items(), key=lambda kv: -kv[1]):
        print(f"  {k:28s} {v}")
    print("-" * 60)
    print("models:", stats["models"])
    print("outputs:")
    for k, v in stats["outputs"].items():
        print(f"  {k}: {v}")
    print(f"  stats.json: {DATA / 'stats.json'}")
    print("=" * 60)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="LAB 19 · filter raw rollouts")
    p.add_argument("--raw", type=Path, default=DATA / "raw_rollouts.jsonl")
    p.add_argument("--out-dir", type=Path, default=DATA)
    p.add_argument("--verifier-version", choices=("v1", "v2"), default="v2")
    p.add_argument("--spot-check", type=int, default=30)
    p.add_argument("--seed", type=int, default=19, help="RNG seed for spot-check sample")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.raw.exists():
        print(f"Missing raw file: {args.raw}", file=sys.stderr)
        print("Run: python -m src.generate --pilot", file=sys.stderr)
        return 1
    stats = filter_dataset(
        args.raw,
        out_dir=args.out_dir,
        verifier_version=args.verifier_version,
        spot_check_n=args.spot_check,
        seed=args.seed,
    )
    _print_stats(stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
