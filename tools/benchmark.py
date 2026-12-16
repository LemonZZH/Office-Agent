#!/usr/bin/env python3
"""Prepare a blinded PPTX comparison and aggregate independently supplied reviews."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import re
import shutil
import sys
import uuid
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile, ZipInfo

CRITERIA = ("accuracy", "narrative", "visual_design", "editability", "delivery")
CANDIDATES = ("office_agent", "ppt_master")
MIN_SCENARIOS, MIN_HUMANS, TARGET_WINS = 3, 3, 2
IDENTITY_TERMS = ("Office-Agent", "Office Agent", "office_agent", "PPT Master", "PPTMaster", "ppt_master")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def resolve(base, value):
    return (base / value).resolve()


def blinded_pptx(source, destination, identity_terms):
    """Remove document provenance; reject identity in content rather than changing it."""
    try:
        with ZipFile(source) as original:
            names = set(original.namelist())
            require({"[Content_Types].xml", "ppt/presentation.xml"} <= names, "not a PPTX package")
            require(sum(i.file_size for i in original.infolist()) <= 256 * 1024 * 1024,
                    "PPTX exceeds the 256 MiB uncompressed review limit")
            require(not any("vbaproject" in n.lower() for n in names), "macro-enabled input is not supported")
            require(not any(term.casefold() in name.casefold() for name in names for term in identity_terms if term),
                    "identity is visible in a package part name; prepare an anonymous source deck")
            parts = []
            for info in original.infolist():
                data = original.read(info)
                if info.filename.endswith((".xml", ".rels")):
                    require(b"<!DOCTYPE" not in data.upper(), "DOCTYPE is not supported")
                    root = ET.fromstring(data)
                    if info.filename.startswith("docProps/"):
                        # Metadata can expose application, author, title, local path or custom properties.
                        root.clear()
                        data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
                    else:
                        values = list(root.itertext()) + [v for node in root.iter() for v in node.attrib.values()]
                        content = " ".join(values).casefold()
                        require(not any(term.casefold() in content for term in identity_terms if term),
                                f"identity is visible in {info.filename}; remove tool branding before review")
                parts.append((info, data))
        with ZipFile(destination, "w") as output:
            for info, data in parts:
                anonymous_info = ZipInfo(info.filename, (2026, 1, 1, 0, 0, 0))
                anonymous_info.compress_type = info.compress_type
                output.writestr(anonymous_info, data)
    except BadZipFile as exc:
        raise ValueError(f"invalid PPTX: {source}") from exc


def run_details(candidate, base, request_hash):
    """Only explicitly completed, documented runs can enter the reviewer bundle."""
    require(candidate.get("status") in ("pending", "complete"), "run status must be pending or complete")
    if candidate["status"] == "pending":
        return None
    require(isinstance(candidate.get("pptx"), str), "complete run needs a PPTX path")
    pptx = resolve(base, candidate["pptx"])
    require(pptx.is_file() and pptx.suffix.lower() == ".pptx", f"PPTX is missing: {pptx}")
    run = candidate.get("run", {})
    require(isinstance(run, dict), "run metadata must be an object")
    for field in ("tool_version", "model", "system_prompt_or_skill_reference", "asset_permissions"):
        require(isinstance(run.get(field), str) and run[field].strip() and
                run[field].strip().casefold() != "pending", f"complete run needs {field}")
    require(isinstance(run.get("model_settings"), dict), "record model_settings, including undisclosed settings")
    require(isinstance(run.get("manual_interventions"), list), "record manual_interventions (an empty list is allowed)")
    require(all(isinstance(x, str) for x in run["manual_interventions"]), "manual_interventions must be strings")
    for field in ("elapsed_seconds", "human_editing_minutes"):
        value = run.get(field)
        require(type(value) in (int, float) and value >= 0, f"record nonnegative {field}")
    require(isinstance(run.get("prompt_file"), str), "record the exact common prompt_file")
    prompt = resolve(base, run["prompt_file"])
    require(prompt.is_file() and digest(prompt) == request_hash,
            "candidate prompt_file differs from the common task; use the same task for both runs")
    return {"pptx": str(pptx), "sha256": digest(pptx), "run": run}


def prepare(config_path, output_path):
    config_path, output = Path(config_path).resolve(), Path(output_path).resolve()
    config, base = read_json(config_path), config_path.parent
    require(not output.exists(), "output already exists; use a new run directory")
    scenarios = config.get("scenarios", [])
    require(config.get("protocol_version") == 1, "unsupported protocol_version")
    require(isinstance(scenarios, list) and scenarios, "no scenarios configured")
    require(all(isinstance(s, dict) for s in scenarios), "scenarios must be objects")
    ids = [s.get("id") for s in scenarios]
    require(all(isinstance(x, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]*", x) for x in ids), "invalid scenario id")
    require(len(set(ids)) == len(ids), "duplicate scenario id")
    extra_identities = config.get("identity_terms", [])
    require(isinstance(extra_identities, list) and all(isinstance(s, str) for s in extra_identities),
            "identity_terms must be a list of strings")
    identities = [*IDENTITY_TERMS, *extra_identities]
    bundle = {"protocol_version": 1, "bundle_id": str(uuid.uuid4()), "tasks": []}
    mapping = {**bundle, "config_sha256": digest(config_path), "criteria": list(CRITERIA),
               "conditions": config.get("conditions", {}), "tasks": []}
    staged = output.with_name(output.name + ".tmp-" + uuid.uuid4().hex)
    review_root = staged / "review"
    review_root.mkdir(parents=True)
    (staged / "organizer").mkdir(mode=0o700)
    try:
        for index, scenario in enumerate(scenarios, 1):
            task_id = f"task-{index:02}"
            request = resolve(base, scenario["request"])
            require(request.is_file(), f"common request missing: {request}")
            materials = [resolve(base, p) for p in scenario.get("materials", [])]
            require(materials and all(p.is_file() for p in materials), f"common source material missing: {scenario['id']}")
            require(len({p.name for p in materials}) == len(materials), "source material basenames must be unique")
            candidates = scenario.get("candidates", {})
            require(set(candidates) == set(CANDIDATES), "each task needs office_agent and ppt_master run records")
            details = {name: run_details(candidates[name], base, digest(request)) for name in CANDIDATES}
            ready = all(details.values())
            if ready:
                conditions = config.get("conditions", {})
                for field in ("page_budget", "time_limit_seconds"):
                    require(type(conditions.get(field)) is int and conditions[field] > 0,
                            f"agree a positive common {field} before preparing a complete comparison")
                require(type(conditions.get("human_editing_minutes_limit")) is int and
                        conditions["human_editing_minutes_limit"] >= 0, "agree a nonnegative human editing limit")
                for field in ("network_policy", "asset_policy", "player_environment", "font_environment"):
                    require(isinstance(conditions.get(field), str) and conditions[field].strip(),
                            f"agree a common {field} before preparing a complete comparison")
                for name, detail in details.items():
                    require(detail["run"]["elapsed_seconds"] <= conditions["time_limit_seconds"],
                            f"{name} exceeds the common time limit; document and rerun both under the same conditions")
                    require(detail["run"]["human_editing_minutes"] <= conditions["human_editing_minutes_limit"],
                            f"{name} exceeds the common human editing limit")
                for source in (request, *materials):
                    require(source.suffix.lower() in (".md", ".txt", ".json"),
                            "common review materials must be plain UTF-8 text; cite original PDFs by URL")
                    content = (source.name + " " + source.read_text(encoding="utf-8")).casefold()
                    require(not any(term.casefold() in content for term in identities if term),
                            f"identity is visible in common material {source.name}; use a legally anonymous common snapshot, without deleting required copyright notices")
            public = {"task_id": task_id, "status": "ready" if ready else "pending"}
            private = {**public, "scenario_id": scenario["id"], "request_sha256": digest(request),
                       "materials": [{"path": str(p), "sha256": digest(p)} for p in materials],
                       "candidates": details, "labels": {}}
            if ready:
                folder = review_root / task_id
                (folder / "materials").mkdir(parents=True)
                shutil.copy2(request, folder / "request.md")
                for p in materials:
                    shutil.copy2(p, folder / "materials" / p.name)
                order = list(CANDIDATES)
                random.SystemRandom().shuffle(order)
                for label, name in zip(("A", "B"), order):
                    target = folder / (label + ".pptx")
                    blinded_pptx(details[name]["pptx"], target, identities)
                    with ZipFile(target) as deck:
                        root = ET.fromstring(deck.read("ppt/presentation.xml"))
                        ns = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
                        count = len(root.findall(ns + "sldIdLst/" + ns + "sldId"))
                        require(0 < count <= conditions["page_budget"], "deck exceeds the common page budget or has no slides")
                    private["labels"][label] = {"candidate": name, "review_sha256": digest(target)}
            bundle["tasks"].append(public)
            mapping["tasks"].append(private)
        write_json(review_root / "tasks.json", bundle)
        write_json(review_root / "environment.json", {k: config.get("conditions", {}).get(k)
                   for k in ("page_budget", "player_environment", "font_environment")})
        write_json(staged / "organizer/mapping.json", mapping)
        template = {"bundle_id": bundle["bundle_id"], "status": "pending",
                    "reviewer": {"id": None, "kind": "human", "independence_attested": False},
                    "tasks": [{"task_id": t["task_id"], "status": "pending", "preference": None,
                               "scores": {label: {k: None for k in CRITERIA} for label in ("A", "B")},
                               "comment": ""} for t in bundle["tasks"]]}
        write_json(review_root / "review-template.json", template)
        (review_root / "INSTRUCTIONS.md").write_text(
            "# Independent review / 独立评审\n\n"
            "Only ready tasks are reviewable. Read request.md and materials, then inspect both A.pptx and B.pptx "
            "in the same player, viewport and font environment. Do not seek generator identities or other reviewers' votes.\n\n"
            "Copy review-template.json to a personal review file. Assign an agreed unique reviewer ID; use kind=human "
            "only for a real person. Attest independence only if you did not create, edit or supervise either result. "
            "Model-assisted checks use kind=model and never count toward the human gate.\n\n"
            "For each completed task score both decks 1–5 on accuracy, narrative, visual_design, editability and delivery "
            "(1=unusable, 3=usable with edits, 5=ready for this task). Record preference A, B or tie and a brief reason. "
            "Test editability by editing a copy of a text, chart or diagram; test delivery in slideshow mode. "
            "Leave unreviewed tasks pending with null values. Set the file status=submitted when returning it.\n\n"
            "仅评价 ready 任务；独立填写，不与他人协商。未完成的任务保留 pending。原生播放、字体缺失等环境差异应记入 comment。\n",
            encoding="utf-8")
        staged.rename(output)
    except Exception:
        shutil.rmtree(staged)
        raise
    return {"review_package": str(output / "review"), "organizer_only": str(output / "organizer/mapping.json"),
            "ready_tasks": sum(t["status"] == "ready" for t in bundle["tasks"]),
            "pending_tasks": sum(t["status"] != "ready" for t in bundle["tasks"])}


def aggregate(mapping_path, review_paths):
    mapping = read_json(mapping_path)
    tasks = {t["task_id"]: t for t in mapping["tasks"]}
    require(len(tasks) == len(mapping["tasks"]), "duplicate task in mapping")
    votes = {task: [] for task in tasks}
    scores = {task: [] for task in tasks}
    seen, humans, complete_humans, auxiliary = set(), set(), set(), []
    pending_files = 0
    for path in review_paths:
        review = read_json(path)
        require(review.get("bundle_id") == mapping["bundle_id"], f"review belongs to another bundle: {path}")
        require(review.get("status") in ("pending", "submitted"), "review status must be pending or submitted")
        if review["status"] == "pending":
            pending_files += 1
            continue
        reviewer = review.get("reviewer", {})
        require(isinstance(reviewer, dict), "reviewer must be an object")
        reviewer_id = reviewer.get("id")
        require(isinstance(reviewer_id, str) and reviewer_id.strip(), "submitted review needs a reviewer ID")
        normalized = reviewer_id.strip().casefold()
        require(normalized not in seen, f"duplicate reviewer: {reviewer_id}")
        seen.add(normalized)
        require(reviewer.get("kind") in ("human", "model"), "reviewer kind must be human or model")
        eligible = reviewer["kind"] == "human" and reviewer.get("independence_attested") is True
        if not eligible:
            auxiliary.append({"reviewer_id": reviewer_id, "reason": "model or independence not attested"})
        submitted = review.get("tasks", [])
        require(isinstance(submitted, list) and all(isinstance(t, dict) for t in submitted), "review tasks must be objects")
        task_ids = [t.get("task_id") for t in submitted]
        require(all(isinstance(t, str) for t in task_ids), "task IDs must be strings")
        require(len(set(task_ids)) == len(task_ids), f"duplicate task in review: {reviewer_id}")
        require(set(task_ids) <= set(tasks), f"unknown task in review: {reviewer_id}")
        completed = set()
        for entry in submitted:
            require(entry.get("status") in ("pending", "completed"), "task status must be pending or completed")
            if entry["status"] == "pending":
                continue
            task_id = entry["task_id"]
            require(tasks[task_id]["status"] == "ready", "cannot review a task with missing comparison inputs")
            require(entry.get("preference") in ("A", "B", "tie"), "completed task needs A, B or tie preference")
            require(isinstance(entry.get("scores"), dict), "scores must be an object")
            for label in ("A", "B"):
                values = entry.get("scores", {}).get(label, {})
                require(isinstance(values, dict), "criterion scores must be an object")
                require(set(values) == set(CRITERIA), "completed task needs every criterion for both decks")
                require(all(type(v) is int and 1 <= v <= 5 for v in values.values()), "scores must be integers 1–5")
            require(isinstance(entry.get("comment"), str) and entry["comment"].strip(), "completed task needs a reason")
            if eligible:
                humans.add(normalized)
                completed.add(task_id)
                preference = entry["preference"]
                votes[task_id].append("tie" if preference == "tie" else tasks[task_id]["labels"][preference]["candidate"])
                scores[task_id].append({tasks[task_id]["labels"][label]["candidate"]: entry["scores"][label]
                                        for label in ("A", "B")})
        if eligible and completed == set(tasks):
            complete_humans.add(normalized)
    results = []
    for task_id, task in tasks.items():
        total = len(votes[task_id])
        counts = {name: votes[task_id].count(name) for name in (*CANDIDATES, "tie")}
        complete = task["status"] == "ready" and total >= MIN_HUMANS
        won = complete and counts["office_agent"] > total / 2
        means = {name: {key: round(sum(row[name][key] for row in scores[task_id]) / total, 3)
                        for key in CRITERIA} for name in CANDIDATES} if total else {}
        results.append({"scenario_id": task["scenario_id"], "status": "complete" if complete else "pending",
                        "independent_human_reviews": total, "preferences": counts,
                        "office_agent_majority_win": bool(won), "mean_scores": means})
    formal_complete = len(tasks) >= MIN_SCENARIOS and len(complete_humans) >= MIN_HUMANS and all(r["status"] == "complete" for r in results)
    wins = sum(r["office_agent_majority_win"] for r in results)
    return {"bundle_id": mapping["bundle_id"], "status": ("met" if wins >= TARGET_WINS else "not_met") if formal_complete else "pending",
            "formal_comparison_complete": formal_complete, "minimum_scenarios": MIN_SCENARIOS,
            "minimum_independent_humans_per_scenario": MIN_HUMANS, "target_majority_wins": TARGET_WINS,
            "independent_humans_counted": len(humans), "office_agent_majority_wins": wins,
            "independent_humans_completed_all_tasks": len(complete_humans),
            "pending_review_files": pending_files, "auxiliary_reviews_not_counted": auxiliary, "scenarios": results,
            "caveat": "Independence is attested by reviewers and must be verified by the organizer; this tool cannot establish human identity."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_cli = commands.add_parser("prepare", help="create review/ and a separate organizer-only map")
    prepare_cli.add_argument("config", type=Path)
    prepare_cli.add_argument("--out", type=Path, required=True)
    aggregate_cli = commands.add_parser("aggregate", help="summarize supplied reviews without inventing missing scores")
    aggregate_cli.add_argument("--mapping", type=Path, required=True)
    aggregate_cli.add_argument("--reviews", type=Path, nargs="*", default=[])
    aggregate_cli.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = prepare(args.config, args.out) if args.command == "prepare" else aggregate(args.mapping, args.reviews)
        if args.command == "aggregate":
            require(args.out.resolve() not in {p.resolve() for p in [args.mapping, *args.reviews]},
                    "summary output must not overwrite the mapping or a review")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.out, result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, KeyError, OSError, ET.ParseError) as exc:
        print(f"benchmark: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
