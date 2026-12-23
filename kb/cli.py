"""Command-line interface for the personal research & knowledge environment."""

from __future__ import annotations

import argparse
import json
import sys
from time import monotonic
from pathlib import Path
from typing import Any, Sequence

from kb import __version__
from kb.dump import DumpError, capture_dump, develop_dump, list_dumps, open_in_vscode, select_dump
from kb.indexer import build_index
from kb.learning import load_sessions, project_learning, project_progress, record_session
from kb.loader import load_repository
from kb.mcp_server import serve_stdio
from kb.paths import RepoPaths, find_repo_root
from kb.presenter import (
    PresentationError,
    render_all_showcases,
    render_project_showcase,
)
from kb.query import (
    QueryError,
    find_path,
    get_collection,
    get_context,
    get_entity,
    list_tags,
    search,
)
from kb.runner import (
    RunnerError,
    clean_project_cache,
    inspect_project_cache,
    run_project,
    run_project_tests,
)
from kb.scaffold import ScaffoldError, create_collection, create_note, create_project
from kb.site_build import status
from kb.validator import validate_learning_paths, validate_repository


def _cmd_check(root: Path, *, strict: bool, as_json: bool) -> int:
    repo = load_repository(root)
    diagnostics = validate_repository(repo)
    errors = [d for d in diagnostics if d.level == "error"]
    warnings = [d for d in diagnostics if d.level == "warning"]

    if as_json:
        payload = {
            "ok": len(errors) == 0 and (not strict or len(warnings) == 0),
            "counts": {
                "notes": len(repo.notes),
                "collections": len(repo.collections),
                "projects": len(repo.projects),
                "references": len(repo.references),
                "errors": len(errors),
                "warnings": len(warnings),
            },
            "diagnostics": [d.to_dict() for d in diagnostics],
        }
        print(json.dumps(payload, indent=2))
    else:
        for diag in diagnostics:
            tag = "ERROR" if diag.level == "error" else "WARN "
            print(f"[{tag}] {diag.path} ({diag.code}): {diag.message}")
        summary = (
            f"Checked {len(repo.notes)} notes, {len(repo.collections)} collections, "
            f"{len(repo.projects)} projects, {len(repo.references)} references: "
            f"{len(errors)} error(s), {len(warnings)} warning(s)."
        )
        print(summary)

    if errors or (strict and warnings):
        return 1
    return 0


def _cmd_list(root: Path, *, kind: str, as_json: bool) -> int:
    repo = load_repository(root)
    data: dict[str, list[dict[str, object]]] = {}

    if kind in {"all", "notes"}:
        data["notes"] = [
            {
                "id": n.id,
                "title": n.title,
                "topic": n.topic,
                "format": n.source_format,
                "status": n.status,
                "tags": list(n.tags),
                "path": n.file_path,
            }
            for n in repo.notes
        ]
    if kind in {"all", "collections"}:
        data["collections"] = [
            {
                "id": c.id,
                "title": c.title,
                "status": c.status,
                "importance": c.importance,
                "items": len(c.items),
                "path": c.file_path,
            }
            for c in repo.collections
        ]
    if kind in {"all", "projects"}:
        data["projects"] = [
            {
                "id": p.id,
                "title": p.title,
                "status": p.status,
                "stages": list(p.stages.keys()),
                "path": p.dir_path,
            }
            for p in repo.projects
        ]

    if as_json:
        print(json.dumps(data, indent=2))
        return 0

    for section, rows in data.items():
        print(f"{section.upper()} ({len(rows)}):")
        if not rows:
            print("  (none)")
            continue
        for row in rows:
            print(f"  - {row['id']}: {row['title']} [{row['status']}] ({row['path']})")
    return 0


def _cmd_new(root: Path, args: argparse.Namespace) -> int:
    paths = RepoPaths(root.resolve())
    try:
        if args.entity == "note":
            created = create_note(
                root,
                args.id,
                title=args.title,
                topic=args.topic,
                subdir=args.dir,
                as_qmd=args.qmd,
            )
        elif args.entity == "collection":
            created = create_collection(
                root,
                args.id,
                title=args.title,
                description=args.description,
                importance=args.importance,
            )
        elif args.entity == "project":
            created = create_project(
                root,
                args.id,
                title=args.title,
                summary=args.summary,
                roadmap=args.roadmap,
                language=args.language,
            )
        else:
            raise ScaffoldError(f"Unsupported entity type '{args.entity}'.")
    except ScaffoldError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Created {args.entity} '{args.id}' at {paths.rel(created)}")
    return 0


def _cmd_dump(root: Path, args: argparse.Namespace) -> int:
    try:
        if args.dump_action == "ls":
            rows = list_dumps(root)
            if not rows:
                print("No dumps yet. Run `kb dump` to start one.")
            for entry, preview in rows:
                print(f"{entry.id}  {entry.created:%Y-%m-%d %H:%M} UTC  {preview}")
            return 0

        if args.dump_action == "develop":
            entry = select_dump(root, args.id)
            print(f"Developing {entry.id} ({entry.path.relative_to(root)})…", flush=True)
            path = develop_dump(root, entry)
            print(f"Proposal saved at {path.relative_to(root)}. No notes or collections changed.")
            print("After reviewing it, ask your Atlas agent to apply the approved proposal.")
        else:
            entry = capture_dump(root)
            path = entry.path
            print(f"Created dump {entry.id} at {path.relative_to(root)}")
    except (DumpError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        open_in_vscode(path)
    except (DumpError, OSError) as exc:
        print(f"Could not open VS Code: {exc} Open this file manually: {path}", file=sys.stderr)
    return 0


def _cmd_index(root: Path, *, as_json: bool) -> int:
    stats = build_index(root)
    if as_json:
        print(json.dumps(stats.to_dict(), indent=2))
    else:
        print(
            f"Indexed {stats.notes} notes, {stats.collections} collections, "
            f"{stats.projects} projects, {stats.references} references "
            f"({stats.tags} unique tags, {stats.edges} edges) -> {stats.db_path}"
        )
    return 0


def _cmd_search(root: Path, args: argparse.Namespace) -> int:
    try:
        results = search(
            root,
            args.query,
            kind=args.kind,
            topic=args.topic,
            status=args.status,
            tags=args.tag,
            any_tags=args.any_tag,
            limit=args.limit,
        )
    except QueryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(results, indent=2))
        return 0

    if not results:
        print("No matches found.")
        return 0

    for item in results:
        tag_str = f"  #{', #'.join(item['tags'])}" if item["tags"] else ""
        status_str = f" [{item['status']}]" if item["status"] else ""
        print(f"{item['urn']} - {item['title']}{status_str}{tag_str}")
        if item["summary"]:
            print(f"  {item['summary']}")
        if item["snippet"]:
            snippet = " ".join(item["snippet"].split())
            print(f"  ... {snippet}")
    return 0


def _cmd_tags(root: Path, *, kind: str | None, as_json: bool) -> int:
    try:
        rows = list_tags(root, kind=kind)
    except QueryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if as_json:
        print(json.dumps(rows, indent=2))
        return 0

    if not rows:
        print("No tags indexed.")
        return 0

    for row in rows:
        print(f"  {row['tag']} ({row['count']})")
    return 0


def _cmd_info(root: Path, args: argparse.Namespace) -> int:
    try:
        entity = get_entity(root, args.identifier, include_body=args.body)
    except QueryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(entity, indent=2))
        return 0

    print(f"{entity['urn']} - {entity['title']}")
    meta_bits = [f"kind={entity['kind']}"]
    if entity["type"] and entity["type"] != entity["kind"]:
        meta_bits.append(f"type={entity['type']}")
    if entity.get("topic"):
        meta_bits.append(f"topic={entity['topic']}")
    if entity["status"]:
        meta_bits.append(f"status={entity['status']}")
    if entity["file_path"]:
        meta_bits.append(f"path={entity['file_path']}")
    print(f"  {' | '.join(meta_bits)}")
    if entity["tags"]:
        print(f"  tags: {', '.join(entity['tags'])}")
    if entity["summary"]:
        print(f"  summary: {entity['summary']}")

    if entity["collections"]:
        print("  collections:")
        for c in entity["collections"]:
            print(f"    - #{c['position']} in {c['urn']} ({c['title']})")
    if entity["outgoing"]:
        print("  outgoing:")
        for e in entity["outgoing"]:
            pos = f" #{e['position']}" if e["position"] is not None else ""
            print(f"    - [{e['rel']}{pos}] -> {e['urn']} ({e['title']})")
    if entity["incoming"]:
        print("  backlinks:")
        for e in entity["incoming"]:
            pos = f" #{e['position']}" if e["position"] is not None else ""
            print(f"    - [{e['rel']}{pos}] <- {e['urn']} ({e['title']})")
    if entity.get("runs"):
        print("  runs:")
        for r in entity["runs"]:
            dur = f" ({r['duration_sec']:.2f}s)" if r["duration_sec"] is not None else ""
            metrics_tag = " [metrics]" if r.get("metrics") is not None else ""
            print(f"    - {r['stage']}: {r['status']} @ {r['ran_at']}{dur}{metrics_tag}")
    if args.body and entity.get("body"):
        print("\n--- BODY ---")
        print(entity["body"].strip())
    return 0


def _cmd_collection(root: Path, args: argparse.Namespace) -> int:
    try:
        collection_data = get_collection(root, args.id)
    except QueryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(collection_data, indent=2))
        return 0

    print(f"{collection_data['urn']} - {collection_data['title']} [{collection_data['status']}]")
    if collection_data.get("school"):
        print(f"  course: {collection_data['code']} | {collection_data['school']['title']}")
    if path := collection_data.get("path"):
        print(f"  path: {path['title']} ({path['position']} of {len(path['courses'])})")
    if collection_data.get("importance") is not None:
        print(f"  importance: {collection_data['importance']}/6")
    if collection_data["description"]:
        print(f"  {collection_data['description']}")
    if collection_data["tags"]:
        print(f"  tags: {', '.join(collection_data['tags'])}")

    def print_items(items: list[dict[str, Any]], indent: str = "    ") -> None:
        for item in items:
            print(f"{indent}{item['position']}. {item['urn']} - {item['title']}")
            if item["note"]:
                print(f"{indent}   {item['note']}")

    if lessons := collection_data.get("lessons"):
        print("  lessons:")
        for number, lesson in enumerate(lessons, start=1):
            duration = f" ({lesson['minutes']} min)" if lesson["minutes"] is not None else ""
            print(f"    {number}. {lesson['title']}{duration}")
            if question := lesson.get("question"):
                print(f"       {question}")
            if body := lesson.get("body"):
                for line in body.splitlines():
                    print(f"       {line}")
            print(f"       {lesson['objective']}")
            print_items(lesson["items"], indent="       ")
            if resources := lesson.get("resources"):
                print("       Resources:")
                for line in resources.splitlines():
                    print(f"         {line}")
        if further_items := [item for item in collection_data["items"] if "lesson" not in item]:
            print("  further material:")
            print_items(further_items)
    else:
        print("  items:")
        if not collection_data["items"]:
            print("    (empty)")
        print_items(collection_data["items"])
    return 0


def _cmd_context(root: Path, args: argparse.Namespace) -> int:
    try:
        ctx = get_context(root, args.identifier, depth=args.depth, include_body=not args.no_body)
    except QueryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(ctx, indent=2))
        return 0

    ent = ctx["entity"]
    print(f"CONTEXT for {ent['urn']} - {ent['title']} (depth={ctx['depth']})")
    if ent["summary"]:
        print(f"  {ent['summary']}")
    print(f"  neighbors ({len(ctx['neighbors'])}):")
    for nb in ctx["neighbors"]:
        arrow = "->" if nb["direction"] == "outgoing" else "<-"
        print(f"    [d={nb['distance']}] {nb['via']} {arrow}({nb['rel']}) {nb['urn']} - {nb['title']}")
    return 0


def _cmd_path(root: Path, args: argparse.Namespace) -> int:
    try:
        result = find_path(root, args.src, args.dst, max_depth=args.max_depth)
    except QueryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(result, indent=2))
        return 0 if result["found"] else 1

    if not result["found"]:
        print(f"No path found between {result['from']} and {result['to']} within {args.max_depth} hops.")
        return 1

    if not result["steps"]:
        print(f"{result['from']} (same entity)")
        return 0

    for step in result["steps"]:
        arrow = "->" if step["direction"] == "outgoing" else "<-"
        print(f"  {step['from']} {arrow}[{step['rel']}] {step['to']}")
    return 0


def _cmd_run(root: Path, args: argparse.Namespace) -> int:
    try:
        results = run_project(
            root,
            args.project,
            stage=args.stage,
            force=args.force,
            dry_run=args.dry_run,
            strict_env=args.strict_env,
            quiet=args.as_json,
        )
    except RunnerError as exc:
        if args.as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "project": args.project,
                    "stages": [r.to_dict() for r in results],
                },
                indent=2,
            )
        )
    elif not results:
        print(f"Project '{args.project}' defines no stages.")
    return 0


def _cmd_test(root: Path, args: argparse.Namespace) -> int:
    try:
        results = run_project_tests(
            root,
            args.project,
            run_all=args.all,
            quiet=args.as_json,
        )
    except RunnerError as exc:
        if args.as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1

    all_passed = all(r.passed for r in results)
    if args.as_json:
        print(
            json.dumps(
                {
                    "ok": all_passed,
                    "results": [r.to_dict() for r in results],
                },
                indent=2,
            )
        )
    else:
        if not results:
            print("No project test suites configured.")
            return 0
        passed_count = sum(1 for r in results if r.passed)
        for r in results:
            label = "PASS" if r.passed else "FAIL"
            print(f"[{label}] {r.project_id} ({r.duration_seconds:.2f}s)")
        print(f"Summary: {passed_count}/{len(results)} project test suite(s) passed.")

    return 0 if all_passed else 1


def _cmd_cache(root: Path, args: argparse.Namespace) -> int:
    try:
        if args.cache_action == "status":
            statuses = inspect_project_cache(
                root,
                args.project,
                strict_env=args.strict_env,
            )
            if args.as_json:
                print(
                    json.dumps(
                        {
                            "project": args.project,
                            "stages": [s.to_dict() for s in statuses],
                        },
                        indent=2,
                    )
                )
            else:
                if not statuses:
                    print(f"Project '{args.project}' defines no stages.")
                    return 0
                for st in statuses:
                    tag = st.state.upper().ljust(8)
                    detail = "; ".join(st.reasons) if st.reasons else f"cached {st.cached_at or ''}".strip()
                    print(f"[{tag}] {st.stage}: {detail}")
            return 0

        if args.cache_action == "clean":
            cleaned = clean_project_cache(
                root,
                args.project,
                manifests_only=args.manifests_only,
            )
            if args.as_json:
                print(json.dumps(cleaned, indent=2))
            else:
                print(
                    f"Cleaned {cleaned['removed_files']} file(s) from {cleaned['target']}."
                )
            return 0
    except RunnerError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 2


def _cmd_show(root: Path, args: argparse.Namespace) -> int:
    if not args.all and not args.project:
        print("Error: specify a project ID or pass --all.", file=sys.stderr)
        return 1
    if args.all and args.project:
        print("Error: pass either a project ID or --all, not both.", file=sys.stderr)
        return 1

    open_browser = not args.no_open and not args.as_json
    try:
        if args.all:
            result = render_all_showcases(
                root,
                auto_run=args.run,
                open_browser=open_browser,
                quiet=args.as_json,
            )
        else:
            result = render_project_showcase(
                root,
                args.project,
                auto_run=args.run,
                open_browser=open_browser,
                quiet=args.as_json,
            )
    except (PresentationError, RunnerError) as exc:
        if args.as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps({"ok": True, **result.to_dict()}, indent=2))
    else:
        if result.mode == "all":
            print(
                f"Rendered showcase hub -> {result.output_html} "
                f"({len(result.rendered_projects)} ready, "
                f"{len(result.placeholder_projects)} awaiting run)"
            )
        elif result.placeholder_projects:
            print(f"Rendered project roadmap (awaiting computation outputs) -> {result.output_html}")
        else:
            print(f"Rendered showcase -> {result.output_html}")
    return 0


def _cmd_build(root: Path, args: argparse.Namespace) -> int:
    # 1. Validate repository integrity
    started = monotonic()
    status("[CHECK] Validating repository…", quiet=args.as_json)
    repo = load_repository(root)
    diagnostics = validate_repository(repo)
    errors = [d for d in diagnostics if d.level == "error"]
    if errors:
        if args.as_json:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "stage": "check",
                        "errors": [d.to_dict() for d in errors],
                    },
                    indent=2,
                )
            )
        else:
            for d in errors:
                print(f"[ERROR] {d.path} ({d.code}): {d.message}", file=sys.stderr)
            print(f"Build aborted: {len(errors)} validation error(s).", file=sys.stderr)
        return 1

    status(f"[CHECK] ✓ {monotonic() - started:.1f}s", quiet=args.as_json)
    # 2. Rebuild SQLite + FTS5 + graph index
    indexed = monotonic()
    status("[INDEX] Updating search index…", quiet=args.as_json)
    index_stats = build_index(root, repo=repo)
    status(f"[INDEX] ✓ {monotonic() - indexed:.1f}s", quiet=args.as_json)

    # 3. Render Quarto showcase site (unless --skip-site)
    site_result = None
    if not args.skip_site:
        try:
            site_result = render_all_showcases(
                root,
                auto_run=args.run,
                open_browser=False,
                quiet=args.as_json,
                full=args.full,
            )
        except (PresentationError, RunnerError) as exc:
            if args.as_json:
                print(json.dumps({"ok": False, "stage": "site", "error": str(exc)}, indent=2))
            else:
                print(f"Error: {exc}", file=sys.stderr)
            return 1

    if args.as_json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "index": index_stats.to_dict(),
                    "site": site_result.to_dict() if site_result else None,
                },
                indent=2,
            )
        )
    else:
        print(
            f"[CHECK] OK ({index_stats.notes} notes, {index_stats.collections} collections, "
            f"{index_stats.projects} projects)"
        )
        print(f"[INDEX] {index_stats.db_path} ({index_stats.tags} tags, {index_stats.edges} edges)")
        if site_result is not None:
            print(
                f"[SITE ] {site_result.output_html} "
                f"({len(site_result.rendered_projects)} showcase(s), "
                f"{len(site_result.placeholder_projects)} awaiting run)"
            )
        print(f"[DONE ] ✓ Build finished in {monotonic() - started:.1f}s")
    return 0


def _cmd_learn(root: Path, args: argparse.Namespace) -> int:
    repo = load_repository(root)
    project_id = args.project if args.learn_action == "next" else (
        args.lesson.removeprefix("project:").partition("/")[0]
        if args.lesson.startswith("project:") else None
    )
    if project_id is None and repo.curriculum is None:
        print("No curriculum found. Check curriculum.yaml with `kb check`.", file=sys.stderr)
        return 1
    project = None
    if project_id is not None:
        project = next((item for item in repo.projects if item.id == project_id), None)
        if project is None or project.roadmap is None:
            print(f"No roadmap found for project {project_id!r}.", file=sys.stderr)
            return 1
        issues = [
            diag for diag in validate_repository(repo)
            if diag.level == "error" and diag.path.startswith(project.dir_path + "/")
        ]
    else:
        issues = [
            diag for diag in repo.diagnostics if diag.code == "invalid-learning-field"
        ] + validate_learning_paths(repo)
    if issues:
        for diag in issues:
            print(f"{diag.path}: {diag.message}", file=sys.stderr)
        return 1

    if args.learn_action == "log":
        try:
            assessment = json.loads(args.assessment) if args.assessment is not None else None
            if args.assessment is not None and not isinstance(assessment, dict):
                raise ValueError("--assessment expects a JSON object.")
            session = record_session(
                repo, args.lesson, outcome=args.outcome, next_action=args.next_action,
                phase=args.phase, minutes=args.minutes, evidence=args.evidence,
                assessment=assessment, session_id=args.id,
            )
        except (ValueError, OSError) as exc:
            print(f"Could not save session: {exc}", file=sys.stderr)
            return 1
        print(f"Saved {session.lesson} on {session.timestamp.date().isoformat()} ({session.id}).")
        print(f"Next: {session.next_action}")
        return 0

    sessions, diagnostics = load_sessions(repo)
    if diagnostics:
        for diagnostic in diagnostics:
            print(f"{diagnostic.path}: {diagnostic.message}", file=sys.stderr)
        return 1
    if project is not None:
        assert project.roadmap is not None
        progress = project_progress(repo, project, sessions)
        milestone = next(
            (item for item in project.roadmap.milestones if item.id == progress["next_milestone"]),
            None,
        )
        target = f"{project.urn}/{milestone.id}" if milestone is not None else None
        next_action = (
            progress["milestones"][milestone.id]["next_action"] or milestone.objective
            if milestone is not None else None
        )
        if args.as_json:
            print(json.dumps({
                "project_id": project.id, "title": project.title, **progress,
                "target": target, "next_action": next_action,
            }, indent=2, ensure_ascii=False))
        elif milestone is not None:
            print(f"{project.title}: {milestone.mode.title()} · {milestone.title}")
            print(f"  {target}")
            print(f"  Next: {next_action}")
        else:
            print(f"{project.title}: All milestones complete.")
        return 0
    schools = project_learning(repo, sessions)["schools"]
    if args.school is not None:
        schools = [school for school in schools if school["id"] == args.school]
        if not schools:
            print(f"Unknown school: {args.school}", file=sys.stderr)
            return 1
    if args.as_json:
        print(json.dumps(schools, indent=2, ensure_ascii=False))
    elif not schools:
        print("No schools configured.")
    else:
        for school in schools:
            for route in school.get("tracks") or [school]:
                lesson = route["next"]
                if lesson is None:
                    message = "Track complete." if school.get("tracks") else "Choose a question."
                    print(f"{route['title']}: {message}")
                else:
                    print(f"{route['title']}: {lesson['course_code']} · {lesson['title']}")
                    if question := lesson["question"]:
                        print(f"  {question}")
                    print(f"  {lesson['course_id']}/{lesson['lesson_id']}")
                    print(f"  Next: {lesson['next_action']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kb",
        description="Personal research & knowledge environment CLI.",
    )
    parser.add_argument("--version", action="version", version=f"kb {__version__}")
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Path to repository root (defaults to auto-discovery from cwd).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    check_p = subparsers.add_parser("check", help="Validate schemas, IDs, links, and references.")
    check_p.add_argument("--strict", action="store_true", help="Treat warnings as errors.")
    check_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    list_p = subparsers.add_parser("list", help="List notes, collections, and projects.")
    list_p.add_argument(
        "kind",
        nargs="?",
        default="all",
        choices=("all", "notes", "collections", "projects"),
        help="Entity kind to list (default: all).",
    )
    list_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    index_p = subparsers.add_parser("index", help="Rebuild build/index.db (SQLite + FTS5 + graph).")
    index_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    search_p = subparsers.add_parser(
        "search", help="Search by full-text query (FTS5) and/or multiple tags."
    )
    search_p.add_argument("query", nargs="?", default=None, help="Optional FTS5 search query.")
    search_p.add_argument(
        "--kind",
        choices=("note", "collection", "project", "reference"),
        default=None,
        help="Filter by entity kind.",
    )
    search_p.add_argument("--topic", default=None, help="Filter by note topic folder (notes/<topic>/).")
    search_p.add_argument("--status", default=None, help="Filter by entity status.")
    search_p.add_argument(
        "--tag",
        action="append",
        default=[],
        help="Require tag (repeatable; ALL specified --tag values must match).",
    )
    search_p.add_argument(
        "--any-tag",
        action="append",
        default=[],
        help="Match ANY of these tags (repeatable; OR semantics).",
    )
    search_p.add_argument("--limit", type=int, default=20, help="Maximum results (default: 20).")
    search_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    tags_p = subparsers.add_parser("tags", help="List all indexed tags and counts.")
    tags_p.add_argument(
        "--kind",
        choices=("note", "collection", "project"),
        default=None,
        help="Restrict tag counts to one entity kind.",
    )
    tags_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    info_p = subparsers.add_parser("info", help="Show metadata, collections, links, and backlinks.")
    info_p.add_argument("identifier", help="Entity ID or canonical URN (e.g., attention-scaling or note:attention-scaling).")
    info_p.add_argument("--body", action="store_true", help="Include raw Markdown body.")
    info_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    collection_p = subparsers.add_parser("collection", help="Display an ordered collection with its items and lessons.")
    collection_p.add_argument("id", help="Collection ID or URN.")
    collection_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    ctx_p = subparsers.add_parser(
        "context", help="Retrieve an entity and its N-hop connected neighborhood."
    )
    ctx_p.add_argument("identifier", help="Entity ID or canonical URN.")
    ctx_p.add_argument("--depth", type=int, default=1, help="Graph traversal hops (default: 1).")
    ctx_p.add_argument("--no-body", action="store_true", help="Omit body text of the root entity.")
    ctx_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    path_p = subparsers.add_parser(
        "path", help="Find shortest graph connection between two entities."
    )
    path_p.add_argument("src", help="Starting entity ID or URN.")
    path_p.add_argument("dst", help="Target entity ID or URN.")
    path_p.add_argument("--max-depth", type=int, default=5, help="Maximum hops (default: 5).")
    path_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    run_p = subparsers.add_parser(
        "run", help="Execute project stages in DAG order with explainable caching."
    )
    run_p.add_argument("project", help="Project ID (folder under projects/).")
    run_p.add_argument("--stage", default=None, help="Run only this stage and its dependencies.")
    run_p.add_argument("-f", "--force", action="store_true", help="Ignore cache and re-run stages.")
    run_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Show which stages would run or skip without executing.",
    )
    run_p.add_argument(
        "--strict-env",
        action="store_true",
        help="Invalidate shared-env project stages when root uv.lock changes.",
    )
    run_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    test_p = subparsers.add_parser("test", help="Run tests for a project or all projects.")
    test_p.add_argument("project", nargs="?", default=None, help="Project ID to test.")
    test_p.add_argument("--all", action="store_true", help="Run tests for all projects.")
    test_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    cache_p = subparsers.add_parser("cache", help="Inspect or clean project stage caches.")
    cache_sub = cache_p.add_subparsers(dest="cache_action", required=True)

    cache_status = cache_sub.add_parser("status", help="Explain fresh/stale status for each stage.")
    cache_status.add_argument("project", help="Project ID.")
    cache_status.add_argument(
        "--strict-env",
        action="store_true",
        help="Include root uv.lock changes in shared-env freshness checks.",
    )
    cache_status.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    cache_clean = cache_sub.add_parser("clean", help="Remove cached outputs (or manifests only).")
    cache_clean.add_argument("project", help="Project ID.")
    cache_clean.add_argument(
        "--manifests-only",
        action="store_true",
        help="Delete only outputs/.cache/ manifests while keeping generated files.",
    )
    cache_clean.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    show_p = subparsers.add_parser(
        "show",
        help="Render a project HTML showcase or the --all grid hub from cached outputs.",
    )
    show_p.add_argument("project", nargs="?", default=None, help="Project ID to render.")
    show_p.add_argument(
        "--all",
        action="store_true",
        help="Render all project showcases and the searchable grid hub (build/site/index.html).",
    )
    show_p.add_argument(
        "--run",
        action="store_true",
        help="Run missing required project stages automatically before rendering.",
    )
    show_p.add_argument(
        "--no-open",
        action="store_true",
        help="Render HTML without opening a browser tab.",
    )
    show_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    build_p = subparsers.add_parser(
        "build",
        help="Validate repository, rebuild index.db, and build the showcase grid site.",
    )
    build_p.add_argument(
        "--run",
        action="store_true",
        help="Run missing required project stages before building showcases.",
    )
    build_p.add_argument(
        "--skip-site",
        action="store_true",
        help="Only run check + index without invoking Quarto.",
    )
    build_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    build_p.add_argument(
        "--full", action="store_true",
        help="Rebuild every site page, ignoring the incremental render cache.",
    )

    mcp_p = subparsers.add_parser(
        "mcp",
        help="Start a read-only MCP stdio server exposing knowledge retrieval tools to AI agents.",
    )
    mcp_p.add_argument(
        "--auto-index",
        action="store_true",
        help="Automatically build build/index.db on first query if it does not exist yet.",
    )

    new_p = subparsers.add_parser("new", help="Scaffold a new note, collection, or project.")
    new_sub = new_p.add_subparsers(dest="entity", required=True)

    new_note = new_sub.add_parser("note", help="Create a new note (.ipynb by default; --qmd for Markdown).")
    new_note.add_argument("id", help="Stable kebab-case note ID or '<topic>/<id>' shorthand.")
    new_note.add_argument("--topic", default=None, help="Topic folder under notes/<topic>/ (1 level deep).")
    new_note.add_argument("--dir", default=None, help="Alias for --topic.")
    new_note.add_argument("--qmd", action="store_true", help="Create a plain-text .qmd note instead of .ipynb.")
    new_note.add_argument("--title", default=None, help="Human-readable title.")

    new_collection = new_sub.add_parser("collection", help="Create a new ordered collection manifest.")
    new_collection.add_argument("id", help="Stable kebab-case collection ID.")
    new_collection.add_argument("--title", default=None, help="Human-readable title.")
    new_collection.add_argument("--description", default=None, help="Short collection description.")
    new_collection.add_argument(
        "--importance",
        type=int,
        default=None,
        help="Optional importance rating (integer 1 to 6).",
    )

    new_project = new_sub.add_parser("project", help="Create a computational or guided engineering project.")
    new_project.add_argument("id", help="Stable kebab-case project ID.")
    new_project.add_argument("--title", default=None, help="Human-readable title.")
    new_project.add_argument("--summary", default=None, help="Short project summary.")
    new_project.add_argument("--roadmap", action="store_true", help="Start with a roadmap, without a pipeline or tests.")
    new_project.add_argument("--language", help="Language label for a guided project (requires --roadmap).")

    dump_p = subparsers.add_parser(
        "dump",
        help="Open a blank scratch notebook in VS Code, or develop and list dumps.",
        description="With no subcommand, create and open a blank notebook in VS Code.",
    )
    dump_sub = dump_p.add_subparsers(dest="dump_action")
    develop_p = dump_sub.add_parser("develop", help="Draft a read-only proposal from a saved dump.")
    develop_p.add_argument("id", nargs="?", help="Short dump ID (defaults to the latest non-empty dump).")
    dump_sub.add_parser("ls", help="List recent dumps with IDs and previews.")

    learn_p = subparsers.add_parser("learn", help="Resume or record course and project learning sessions.")
    learn_sub = learn_p.add_subparsers(dest="learn_action", required=True)
    learn_next = learn_sub.add_parser("next", help="Show the next action for a school or project.")
    next_target = learn_next.add_mutually_exclusive_group()
    next_target.add_argument("school", nargs="?", metavar="SCHOOL", help="Optional school ID.")
    next_target.add_argument("--project", metavar="ID", help="Resume a guided project.")
    learn_next.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    learn_log = learn_sub.add_parser("log", help="Save one real learning session to the local log.")
    learn_log.add_argument("lesson", metavar="TARGET", help="COURSE/LESSON or project:ID/MILESTONE.")
    learn_log.add_argument("--outcome", required=True, help="What you worked out (kept in the local log).")
    learn_log.add_argument("--next", required=True, dest="next_action", help="Resume action shown in Atlas.")
    learn_log.add_argument("--phase", choices=("working", "review", "done"), default="working")
    learn_log.add_argument("--minutes", type=int, help="Optional minutes spent.")
    learn_log.add_argument("--evidence", help="Optional note or project URN.")
    learn_log.add_argument("--assessment", help="Optional JSON assessment object. See the README.")
    learn_log.add_argument("--id", help="Optional stable ID for retrying the same entry.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    root = args.root.resolve() if args.root else find_repo_root()

    if args.command == "learn":
        return _cmd_learn(root, args)
    if args.command == "check":
        return _cmd_check(root, strict=args.strict, as_json=args.as_json)
    if args.command == "list":
        return _cmd_list(root, kind=args.kind, as_json=args.as_json)
    if args.command == "index":
        return _cmd_index(root, as_json=args.as_json)
    if args.command == "search":
        return _cmd_search(root, args)
    if args.command == "tags":
        return _cmd_tags(root, kind=args.kind, as_json=args.as_json)
    if args.command == "info":
        return _cmd_info(root, args)
    if args.command == "collection":
        return _cmd_collection(root, args)
    if args.command == "context":
        return _cmd_context(root, args)
    if args.command == "path":
        return _cmd_path(root, args)
    if args.command == "run":
        return _cmd_run(root, args)
    if args.command == "test":
        return _cmd_test(root, args)
    if args.command == "cache":
        return _cmd_cache(root, args)
    if args.command == "show":
        return _cmd_show(root, args)
    if args.command == "build":
        return _cmd_build(root, args)
    if args.command == "mcp":
        return serve_stdio(root, auto_index=args.auto_index)
    if args.command == "new":
        return _cmd_new(root, args)
    if args.command == "dump":
        return _cmd_dump(root, args)

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
