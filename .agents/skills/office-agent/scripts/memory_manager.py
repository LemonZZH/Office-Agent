#!/usr/bin/env python3
"""Portable, reversible preference memory for Office-Agent.

The store lives outside the skill package. ``events.jsonl`` is append-only,
and the JSON indexes are projections that can be rebuilt at any time.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
EVENT_KINDS = {"preference", "feedback", "template", "delivery", "note", "retract"}
SOURCES = {"explicit", "inferred", "observed", "imported", "system"}
POLARITIES = {"prefer", "avoid", "neutral"}
FEEDBACK_OUTCOMES = {"accepted", "modified", "rejected"}
SOURCE_WEIGHT = {"explicit": 1.0, "imported": 0.85, "observed": 0.7, "inferred": 0.55, "system": 0.3}
SCOPE_WEIGHT = {"template_id": 4.0, "scenario": 3.0, "artifact_type": 2.0}


def memory_root(root: str | Path) -> Path:
    path = Path(root).expanduser()
    return path if path.name == "memory" else path / "memory"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _secret(text: str) -> bool:
    lower = text.lower()
    return any(token in lower for token in ("api_key", "api key", "password", "credential", "access_token", "private_key")) or text.startswith(("sk-", "ghp_", "github_pat_"))


def _migrate_markdown(target: Path) -> None:
    """Import the original three Markdown files once, with low confidence."""
    events = target / "events.jsonl"
    profile = target / "profile.md"
    if profile.is_file():
        for line in profile.read_text(encoding="utf-8").splitlines():
            if not line.startswith("-") or ":" not in line:
                continue
            key, value = (part.strip() for part in line[1:].split(":", 1))
            if not key or not value or _secret(f"{key}:{value}"):
                continue
            event = _validate({"kind": "preference", "key": key, "value": value,
                               "polarity": "prefer", "source": "imported", "confidence": 0.5,
                               "scope": {}})
            _append(events, event)
    feedback = target / "feedback.md"
    current_feedback = ""
    if feedback.is_file():
        for line in feedback.read_text(encoding="utf-8").splitlines():
            if line.startswith("- 用户反馈:"):
                current_feedback = line.split(":", 1)[1].strip()
            elif line.startswith("- 提炼规则:") and current_feedback:
                rule = line.split(":", 1)[1].strip()
                if rule and not _secret(current_feedback + rule):
                    event = _validate({"kind": "feedback", "key": "design_rule", "value": rule,
                                       "polarity": "prefer", "source": "imported", "confidence": 0.5,
                                       "scope": {}, "evidence": current_feedback})
                    _append(events, event)
                current_feedback = ""


def init_store(root: str | Path) -> Path:
    target = memory_root(root)
    target.mkdir(parents=True, exist_ok=True)
    events_path = target / "events.jsonl"
    if not events_path.exists():
        _migrate_markdown(target)
    events_path.touch(exist_ok=True)
    defaults = {
        "profile.json": {"schema_version": SCHEMA_VERSION, "updated_at": None, "preferences": []},
        "template-index.json": {"schema_version": SCHEMA_VERSION, "updated_at": None, "templates": []},
        "delivery-index.json": {"schema_version": SCHEMA_VERSION, "updated_at": None, "deliveries": []},
    }
    for name, value in defaults.items():
        if not (target / name).exists():
            _write_json(target / name, value)
    for name, text in {
        "profile.md": "# 用户偏好画像\n\n机器可读状态见 `profile.json`，历史事件见 `events.jsonl`。\n",
        "feedback.md": "# 反馈沉淀\n\n反馈事件写入 `events.jsonl`。\n",
        "decks.md": "# 作品索引\n\n交付记录写入 `delivery-index.json`。\n",
    }.items():
        if not (target / name).exists():
            (target / name).write_text(text, encoding="utf-8")
    return target


def _event_id(event: dict[str, Any]) -> str:
    raw = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "evt-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _validate(event: dict[str, Any]) -> dict[str, Any]:
    if event.get("kind") not in EVENT_KINDS:
        raise ValueError(f"unsupported memory event kind: {event.get('kind')!r}")
    source = event.get("source", "explicit")
    if source not in SOURCES:
        raise ValueError(f"unsupported memory source: {source!r}")
    polarity = event.get("polarity", "neutral")
    if polarity not in POLARITIES:
        raise ValueError(f"unsupported memory polarity: {polarity!r}")
    if event.get("kind") == "retract" and not event.get("target_event_id"):
        raise ValueError("retract events require target_event_id")
    if event.get("outcome") is not None and event.get("outcome") not in FEEDBACK_OUTCOMES:
        raise ValueError(f"unsupported feedback outcome: {event.get('outcome')!r}")
    if event.get("kind") != "retract" and not event.get("key"):
        raise ValueError("memory events require key")
    normalized = dict(event)
    normalized.setdefault("created_at", _now())
    normalized.setdefault("observed_at", normalized["created_at"])
    normalized.setdefault("schema_version", SCHEMA_VERSION)
    normalized.setdefault("scope", {})
    normalized.setdefault("confidence", 1.0 if source == "explicit" else 0.55)
    normalized.setdefault("id", _event_id(normalized))
    normalized["confidence"] = float(normalized["confidence"])
    if not 0 <= normalized["confidence"] <= 1:
        raise ValueError("memory confidence must be between 0 and 1")
    if not isinstance(normalized["scope"], dict):
        raise ValueError("memory scope must be an object")
    return normalized


def _append(path: Path, event: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as stream:
        try:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        except (ImportError, OSError):
            pass
        stream.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
        try:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        except (ImportError, OSError):
            pass


def record(root: str | Path, *, kind: str, key: str | None = None, value: Any = None,
           polarity: str = "neutral", source: str = "explicit", confidence: float | None = None,
           scope: dict[str, str] | None = None, evidence: str | None = None,
           artifact: str | None = None, template_id: str | None = None,
           target_event_id: str | None = None, created_at: str | None = None,
           outcome: str | None = None) -> dict[str, Any]:
    target = init_store(root)
    fields: dict[str, Any] = {"kind": kind, "key": key, "value": value, "polarity": polarity,
                               "source": source, "scope": dict(scope or {})}
    if confidence is not None:
        fields["confidence"] = confidence
    if evidence:
        fields["evidence"] = evidence
    if artifact:
        fields["artifact"] = artifact
    if template_id:
        fields["template_id"] = template_id
    if target_event_id:
        fields["target_event_id"] = target_event_id
    if created_at:
        fields["created_at"] = created_at
    if outcome:
        fields["outcome"] = outcome
    if kind == "retract":
        fields["key"] = None
    if _secret(json.dumps(fields, ensure_ascii=False, sort_keys=True)):
        raise ValueError("refusing to store a credential or secret in user memory")
    event = _validate(fields)
    _append(target / "events.jsonl", event)
    return event


def record_feedback(root: str | Path, *, outcome: str, key: str | None = None,
                    value: Any = None, replacement: Any = None,
                    polarity: str | None = None, source: str = "explicit",
                    confidence: float | None = None, scope: dict[str, str] | None = None,
                    evidence: str | None = None, artifact: str | None = None,
                    template_id: str | None = None, created_at: str | None = None) -> list[dict[str, Any]]:
    """Record an explicit accept, modify, or reject decision.

    A modification is represented by two append-only events: the previous
    choice is marked ``avoid`` and the replacement is marked ``prefer``. This
    keeps the history auditable while letting ``context`` rank the replacement
    for later builds. ``value`` is the choice that was shown to the user;
    ``replacement`` is required for ``modified``.
    """
    if outcome not in FEEDBACK_OUTCOMES:
        raise ValueError(f"feedback outcome must be one of {sorted(FEEDBACK_OUTCOMES)}")
    if polarity is not None and polarity not in POLARITIES:
        raise ValueError(f"unsupported memory polarity: {polarity!r}")
    resolved_key = key
    resolved_value = value
    if not resolved_key and template_id:
        resolved_key, resolved_value = "template_id", template_id
    elif not resolved_key and artifact:
        resolved_key, resolved_value = "artifact", artifact
    if not resolved_key or resolved_value is None:
        raise ValueError("feedback requires --key/--value or --template-id/--artifact")
    common = {
        "source": source,
        "confidence": confidence,
        "scope": scope,
        "evidence": evidence,
        "artifact": artifact,
        "template_id": template_id,
        "created_at": created_at,
        "outcome": outcome,
    }
    events: list[dict[str, Any]] = []
    if outcome == "modified":
        if replacement is None:
            raise ValueError("modified feedback requires --replacement")
        events.append(record(root, kind="feedback", key=resolved_key, value=resolved_value,
                             polarity="avoid", **common))
        events.append(record(root, kind="feedback", key=resolved_key, value=replacement,
                             polarity="prefer", **common))
    else:
        if replacement is not None:
            raise ValueError("--replacement is only valid for modified feedback")
        events.append(record(root, kind="feedback", key=resolved_key, value=resolved_value,
                             polarity=polarity or ("prefer" if outcome == "accepted" else "avoid"),
                             **common))
    return events


# Short API name for callers embedding the memory manager.
feedback = record_feedback


def load_events(root: str | Path) -> list[dict[str, Any]]:
    path = memory_root(root) / "events.jsonl"
    if not path.is_file():
        return []
    result = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            result.append(_validate(json.loads(line)))
        except (ValueError, json.JSONDecodeError) as error:
            raise ValueError(f"invalid memory event at line {number}: {error}") from error
    return result


def active_events(root: str | Path) -> list[dict[str, Any]]:
    events = load_events(root)
    retracted = {event["target_event_id"] for event in events if event["kind"] == "retract"}
    return [event for event in events if event["kind"] != "retract" and event["id"] not in retracted]


def _matches(event: dict[str, Any], scope: dict[str, str]) -> bool:
    event_scope = event.get("scope", {})
    return all(not expected or not actual or actual == expected for key, expected in scope.items() for actual in [event_scope.get(key)])


def _specificity(event: dict[str, Any], scope: dict[str, str]) -> float:
    event_scope = event.get("scope", {})
    return 1.0 + sum(SCOPE_WEIGHT[key] for key, expected in scope.items() if expected and event_scope.get(key) == expected)


def _score(event: dict[str, Any], scope: dict[str, str], now: datetime) -> float:
    age = max(0.0, (now - _time(event["created_at"])).total_seconds() / 86400)
    recency = math.pow(0.5, age / 180.0)
    return event["confidence"] * SOURCE_WEIGHT[event["source"]] * _specificity(event, scope) * recency


def context(root: str | Path, *, artifact_type: str | None = None, scenario: str | None = None,
            template_id: str | None = None, now: str | None = None) -> dict[str, Any]:
    scope = {"artifact_type": artifact_type or "", "scenario": scenario or "", "template_id": template_id or ""}
    current = _time(now) if now else datetime.now(timezone.utc)
    events = [event for event in active_events(root) if _matches(event, scope)]
    groups: dict[str, dict[str, dict[str, Any]]] = {}
    for event in events:
        if event["kind"] not in {"preference", "feedback", "template"} or not event.get("key"):
            continue
        value_key = json.dumps(event.get("value"), ensure_ascii=False, sort_keys=True)
        bucket = groups.setdefault(event["key"], {}).setdefault(value_key, {
            "key": event["key"], "value": event.get("value"), "score": 0.0,
            "prefer": 0.0, "avoid": 0.0, "event_ids": []})
        score = _score(event, scope, current)
        bucket["score"] += score
        bucket[event["polarity"]] += score
        bucket["event_ids"].append(event["id"])
    preferences = []
    for key, values in groups.items():
        ranked = sorted(values.values(), key=lambda item: (-item["score"], str(item["value"])))
        if not ranked:
            continue
        winner = ranked[0]
        ambiguous = len(ranked) > 1 and abs(winner["score"] - ranked[1]["score"]) < 0.15
        preferences.append({"key": key, "value": winner["value"],
                            "decision": "prefer" if winner["prefer"] >= winner["avoid"] else "avoid",
                            "score": round(winner["score"], 4), "status": "ambiguous" if ambiguous else "active",
                            "event_ids": winner["event_ids"]})
    preferences.sort(key=lambda item: (-item["score"], item["key"], str(item["value"])))
    palette_preferences = []
    for item in preferences:
        if item["key"] in {"palette", "palette_id", "paletteId"}:
            palette_preferences.append({"id": str(item["value"]), "polarity": item["decision"], "score": item["score"]})
    return {"schema_version": SCHEMA_VERSION, "generated_at": _now(),
            "scope": {key: value for key, value in scope.items() if value},
            "preferences": preferences, "palette_preferences": palette_preferences,
            "scenario_preferences": {},
            "templates": [item for item in preferences if item["key"] in {"template", "template_id"}],
            "applied_event_ids": [event_id for item in preferences for event_id in item["event_ids"]]}


def materialize(root: str | Path, **scope) -> dict[str, Any]:
    target = init_store(root)
    result = context(target, **scope)
    _write_json(target / "profile.json", {"schema_version": SCHEMA_VERSION, "updated_at": result["generated_at"], "preferences": result["preferences"]})
    _write_json(target / "template-index.json", {"schema_version": SCHEMA_VERSION, "updated_at": result["generated_at"], "templates": result["templates"]})
    deliveries = [event for event in active_events(target) if event["kind"] == "delivery"]
    _write_json(target / "delivery-index.json", {"schema_version": SCHEMA_VERSION, "updated_at": result["generated_at"], "deliveries": deliveries})
    preferences = result["preferences"]
    profile_lines = ["# 用户偏好画像", "", "<!-- 由 events.jsonl 派生，可随时重建。 -->", ""]
    profile_lines.extend(
        f"- {item['key']}: {item['value']}（{item['decision']}，score={item['score']}）"
        for item in preferences
    )
    if not preferences:
        profile_lines.append("- 暂无已授权的长期偏好。")
    (target / "profile.md").write_text("\n".join(profile_lines) + "\n", encoding="utf-8")
    feedback_lines = ["# 反馈沉淀", ""]
    for event in active_events(target):
        if event["kind"] == "feedback":
            feedback_lines.extend([f"## {event['created_at']}", f"- 用户反馈: {event.get('value', '')}", ""])
    if len(feedback_lines) == 2:
        feedback_lines.append("暂无已授权的长期反馈。")
    (target / "feedback.md").write_text("\n".join(feedback_lines) + "\n", encoding="utf-8")
    deck_lines = ["# 作品索引", "", "| deck | 日期 | 场景/模板 | 路径 | 一句话 |", "|---|---|---|---|---|"]
    for event in deliveries:
        value = event.get("value") if isinstance(event.get("value"), dict) else {}
        deck_lines.append("| " + " | ".join(str(value.get(key, event.get(key, ""))).replace("|", "\\|") for key in ("name", "date", "scenario", "path", "summary")) + " |")
    (target / "decks.md").write_text("\n".join(deck_lines) + "\n", encoding="utf-8")
    return result


def cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init"); init.add_argument("root")
    record_parser = commands.add_parser("record")
    record_parser.add_argument("root"); record_parser.add_argument("--kind", choices=sorted(EVENT_KINDS), required=True)
    record_parser.add_argument("--key"); record_parser.add_argument("--value")
    record_parser.add_argument("--polarity", choices=sorted(POLARITIES), default="neutral"); record_parser.add_argument("--source", choices=sorted(SOURCES), default="explicit")
    record_parser.add_argument("--confidence", type=float); record_parser.add_argument("--artifact-type"); record_parser.add_argument("--scenario"); record_parser.add_argument("--template-id"); record_parser.add_argument("--evidence")
    retract_parser = commands.add_parser("retract")
    retract_parser.add_argument("root")
    retract_parser.add_argument("event_id")
    context_parser = commands.add_parser("context"); context_parser.add_argument("root"); context_parser.add_argument("--artifact-type"); context_parser.add_argument("--scenario"); context_parser.add_argument("--template-id"); context_parser.add_argument("--materialize", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "init":
        print(init_store(args.root)); return 0
    if args.command == "record":
        value = args.value
        try:
            value = json.loads(value) if value is not None else None
        except json.JSONDecodeError:
            pass
        event = record(args.root, kind=args.kind, key=args.key, value=value, polarity=args.polarity,
                       source=args.source, confidence=args.confidence,
                       scope={key: value for key, value in {"artifact_type": args.artifact_type, "scenario": args.scenario, "template_id": args.template_id}.items() if value},
                       evidence=args.evidence, target_event_id=value if args.kind == "retract" else None)
        print(json.dumps(event, ensure_ascii=False, indent=2)); return 0
    if args.command == "retract":
        event = record(args.root, kind="retract", target_event_id=args.event_id)
        print(json.dumps(event, ensure_ascii=False, indent=2)); return 0
    kwargs = {key: value for key, value in {"artifact_type": args.artifact_type, "scenario": args.scenario, "template_id": args.template_id}.items() if value}
    result = materialize(args.root, **kwargs) if args.materialize else context(args.root, **kwargs)
    print(json.dumps(result, ensure_ascii=False, indent=2)); return 0


if __name__ == "__main__":
    raise SystemExit(cli())
