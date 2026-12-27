"""Evaluate held-out Build My Look requests; this corpus is not used for training."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from build_look import BuildLookService
from engine import VibeFitEngine, requested_anchor_slot, requested_types_by_slot
from schemas import BuildLookParseRequest


BACKEND = Path(__file__).resolve().parent
CORPUS = BACKEND / "testdata" / "build_look_requests.json"


def _matches(field: str, expected: Any, actual: Any) -> bool:
    if field in {"excluded_colors"}:
        return set(expected) == set(actual or [])
    if field == "anchor_article_types":
        return bool(set(expected) & set(actual or []))
    return expected == actual


def evaluate() -> dict[str, Any]:
    cases = json.loads(CORPUS.read_text(encoding="utf-8"))
    engine = VibeFitEngine(BACKEND / "vibefit_bundle", BACKEND / "images")
    service = BuildLookService(engine, "http://localhost:8000")
    fields = (
        "gender", "anchor_slot", "anchor_article_types", "occasion", "venue",
        "preferred_color", "excluded_colors", "budget_inr", "style_vibe",
    )
    before_correct = {field: 0 for field in fields}
    after_correct = {field: 0 for field in fields}
    details = []

    for case in cases:
        query = case["query"]
        expected = case["expected"]
        old_intent = engine.parse_intent(query)
        old_types = requested_types_by_slot(query)
        old_slot = requested_anchor_slot(query)
        before = old_intent.model_dump()
        before["anchor_slot"] = old_slot
        before["anchor_article_types"] = sorted(old_types.get(old_slot, set())) if old_slot else []

        result = service.parse(BuildLookParseRequest(query=query)).intent.model_dump()
        case_fields = {}
        for field in fields:
            before_ok = _matches(field, expected[field], before.get(field))
            after_ok = _matches(field, expected[field], result.get(field))
            before_correct[field] += int(before_ok)
            after_correct[field] += int(after_ok)
            case_fields[field] = {"before": before_ok, "after": after_ok}
        details.append({"id": case["id"], "query": query, "fields": case_fields})

    count = len(cases)
    return {
        "cases": count,
        "gender_balance": {
            gender: sum(case["expected"]["gender"] == gender for case in cases)
            for gender in ("Men", "Women")
        },
        "field_accuracy": {
            field: {
                "existing_parser": round(before_correct[field] / count, 4),
                "build_my_look": round(after_correct[field] / count, 4),
                "existing_correct": before_correct[field],
                "build_correct": after_correct[field],
            }
            for field in fields
        },
        "notes": [
            "Existing parser means the current trained intent model plus existing deterministic parsing before the Build My Look flow.",
            "Build My Look uses that intent model and deterministic whole-word, item-type, colour and budget rules. Model weights were not retrained.",
            "The hand-authored corpus is evaluation-only and is not imported into any training data.",
            "Item-type accuracy counts a request as correct when the intended catalogue type is among the parser's allowed types.",
        ],
        "failures": [
            {"id": d["id"], "query": d["query"], "fields": [f for f, result in d["fields"].items() if not result["after"]]}
            for d in details if any(not result["after"] for result in d["fields"].values())
        ],
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, ensure_ascii=False))
