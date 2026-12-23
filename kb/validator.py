"""Schema, referential integrity, and DAG cycle validation for a knowledge repository."""

from __future__ import annotations

from pathlib import Path

from kb.learning import load_sessions
from kb.loader import RepositoryData, parse_frontmatter
from kb.schemas import (
    COLLECTION_IMPORTANCE_MAX,
    COLLECTION_IMPORTANCE_MIN,
    COLLECTION_STATUSES,
    Diagnostic,
    NOTE_STATUSES,
    PROJECT_STATUSES,
    extract_citations,
    extract_wikilinks,
    is_valid_slug,
)


def _find_cycle(graph: dict[str, list[str]]) -> list[str] | None:
    """Return one directed cycle path [a, ..., a] if *graph* has a cycle, else None."""
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=visited
    stack: list[str] = []

    def dfs(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for neighbor in graph.get(node, ()):
            if neighbor not in graph:
                continue
            nst = state.get(neighbor, 0)
            if nst == 1:
                idx = stack.index(neighbor)
                return stack[idx:] + [neighbor]
            if nst == 0:
                found = dfs(neighbor)
                if found is not None:
                    return found
        stack.pop()
        state[node] = 2
        return None

    for node in sorted(graph):
        if state.get(node, 0) == 0:
            found = dfs(node)
            if found is not None:
                return found
    return None


def validate_learning_paths(repo: RepositoryData) -> list[Diagnostic]:
    """Check learning structure without requiring unrelated notes or projects to validate."""
    diagnostics: list[Diagnostic] = []

    def error(path: str, code: str, message: str) -> None:
        diagnostics.append(Diagnostic(level="error", code=code, path=path, message=message))

    collections = {collection.id: collection for collection in repo.collections}
    for collection in repo.collections:
        lesson_ids: set[str] = set()
        path = collection.file_path
        for lesson in collection.lessons:
            if not is_valid_slug(lesson.id):
                error(path, "invalid-id", f"Lesson id '{lesson.id}' must be lowercase kebab-case.")
            if lesson.id in lesson_ids:
                error(path, "duplicate-lesson", f"Duplicate lesson id '{lesson.id}'.")
            lesson_ids.add(lesson.id)
        placements: dict[str, str | None] = {}
        for item in collection.items:
            if item.lesson is not None and item.lesson not in lesson_ids:
                error(path, "broken-lesson-ref", f"Item '{item.ref}' names unknown lesson '{item.lesson}'.")
            if item.urn in placements and placements[item.urn] != item.lesson:
                error(path, "conflicting-material-placement",
                      f"Assign '{item.urn}' to one lesson or to further material; link it from other lessons in prose.")
            placements[item.urn] = item.lesson

    if repo.curriculum is None:
        return diagnostics
    path = repo.curriculum.file_path
    seen_schools: set[str] = set()
    seen_courses: set[str] = set()
    seen_codes: set[str] = set()
    for school in repo.curriculum.schools:
        if not is_valid_slug(school.id):
            error(path, "invalid-id", f"School id '{school.id}' must be lowercase kebab-case.")
        if school.id in seen_schools:
            error(path, "duplicate-school", f"Duplicate school id '{school.id}'.")
        seen_schools.add(school.id)

        authored_ids = {course.id for course in school.courses if not course.is_outline}
        track_ids: set[str] = set()
        tracked: set[str] = set()
        lesson_keys = {f"{course_id}/{lesson.id}" for course_id in authored_ids
                       if course_id in collections for lesson in collections[course_id].lessons}
        for track in school.tracks:
            if not is_valid_slug(track.id):
                error(path, "invalid-id", f"Track id '{track.id}' must be lowercase kebab-case.")
            if track.id in track_ids:
                error(path, "duplicate-track", f"Duplicate track id '{track.id}' in '{school.id}'.")
            track_ids.add(track.id)
            for key in track.lessons:
                if key not in lesson_keys:
                    error(path, "broken-track-lesson", f"Track '{track.id}' references unknown school lesson '{key}'.")
                if key in tracked:
                    error(path, "duplicate-track-lesson", f"Lesson '{key}' belongs to more than one track position.")
                tracked.add(key)
        if school.start is not None and school.start not in authored_ids:
            error(path, "invalid-course-start", f"School '{school.id}' start '{school.start}' must name an authored course in this school.")
        if school.courses and school.courses[0].path:
            main = school.paths[0][1]
            first = next((c.id for c in main if not c.is_outline), None)
            if first is None or (school.start is not None and school.start != first):
                error(path, "invalid-course-start", f"School '{school.id}' must begin with an authored main path and start at its first course.")
        for course in school.courses:
            if not is_valid_slug(course.id):
                error(path, "invalid-id", f"Course id '{course.id}' must be lowercase kebab-case.")
            if course.id in seen_courses:
                error(path, "duplicate-course", f"Duplicate course id '{course.id}'.")
            seen_courses.add(course.id)
            code = course.code.casefold()
            if code in seen_codes:
                error(path, "duplicate-course-code", f"Duplicate course code '{course.code}'.")
            seen_codes.add(code)

            collection = collections.get(course.id)
            if course.is_outline and collection is not None:
                error(path, "conflicting-course-outline", f"Course '{course.id}' already has a collection; remove its outline title and question.")
            elif not course.is_outline and collection is None:
                error(path, "broken-course-ref", f"Course '{course.id}' does not have a collection manifest.")
            elif collection is not None and Path(collection.file_path).stem != course.id:
                error(path, "course-file-mismatch", f"Course '{course.id}' must match the collection manifest filename ({collection.file_path}).")

    return diagnostics


def validate_repository(repo: RepositoryData) -> list[Diagnostic]:
    """Run all schema and cross-reference validations and return sorted diagnostics."""
    diagnostics: list[Diagnostic] = list(repo.diagnostics)
    diagnostics.extend(validate_learning_paths(repo))
    _, session_diagnostics = load_sessions(repo)
    diagnostics.extend(session_diagnostics)

    note_by_id: dict[str, str] = {}
    collection_by_id: dict[str, str] = {}
    project_by_id: dict[str, str] = {}

    # 1. ID uniqueness & basic entity checks
    for note in repo.notes:
        if not is_valid_slug(note.id):
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-id",
                    path=note.file_path,
                    message=f"Note id '{note.id}' must be lowercase kebab-case.",
                )
            )
        if note.id in note_by_id:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="duplicate-id",
                    path=note.file_path,
                    message=f"Duplicate note id '{note.id}' (already defined in {note_by_id[note.id]}).",
                )
            )
        else:
            note_by_id[note.id] = note.file_path

        if note.status not in NOTE_STATUSES:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-enum",
                    path=note.file_path,
                    message=f"Invalid note status '{note.status}'. Allowed: {', '.join(sorted(NOTE_STATUSES))}.",
                )
            )

        # Enforce strict 1-level topic folder convention: notes/<topic>/<file>
        rel_parts = Path(note.file_path).parts
        if len(rel_parts) != 3 or rel_parts[0] != "notes":
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-note-path",
                    path=note.file_path,
                    message=(
                        "Notes must live exactly one folder deep under notes/<topic>/<file> "
                        f"(got '{note.file_path}')."
                    ),
                )
            )
        elif not is_valid_slug(rel_parts[1]):
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-topic-folder",
                    path=note.file_path,
                    message=f"Note topic folder '{rel_parts[1]}' must be lowercase kebab-case.",
                )
            )

        if note.source_format not in {"ipynb", "qmd"}:
            diagnostics.append(
                Diagnostic(
                    level="warning",
                    code="legacy-note-format",
                    path=note.file_path,
                    message=(
                        f"Note uses '.{note.source_format}'; prefer Quarto-native '.ipynb' or '.qmd'."
                    ),
                )
            )

        # Enforce single source of truth: collection/project/topic ownership must not be duplicated in notes
        if "topic" in note.raw_metadata:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="duplicated-ownership",
                    path=note.file_path,
                    message="Notes must not declare 'topic'; topic is derived from the notes/<topic>/ folder.",
                )
            )
        if "collections" in note.raw_metadata:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="duplicated-ownership",
                    path=note.file_path,
                    message="Notes must not declare 'collections'; define collection membership in collections/*.yaml instead.",
                )
            )
        if "projects" in note.raw_metadata:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="duplicated-ownership",
                    path=note.file_path,
                    message="Notes must not declare 'projects'; link notes from projects/*/project.yaml instead.",
                )
            )

        for tag in note.tags:
            if not is_valid_slug(tag):
                diagnostics.append(
                    Diagnostic(
                        level="warning",
                        code="invalid-tag",
                        path=note.file_path,
                        message=f"Tag '{tag}' should be lowercase kebab-case.",
                    )
                )

    for col in repo.collections:
        if not is_valid_slug(col.id):
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-id",
                    path=col.file_path,
                    message=f"Collection id '{col.id}' must be lowercase kebab-case.",
                )
            )
        if col.id in collection_by_id:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="duplicate-id",
                    path=col.file_path,
                    message=f"Duplicate collection id '{col.id}' (already defined in {collection_by_id[col.id]}).",
                )
            )
        else:
            collection_by_id[col.id] = col.file_path

        if col.status not in COLLECTION_STATUSES:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-enum",
                    path=col.file_path,
                    message=f"Invalid collection status '{col.status}'. Allowed: {', '.join(sorted(COLLECTION_STATUSES))}.",
                )
            )
        if col.importance is not None and not (
            COLLECTION_IMPORTANCE_MIN <= col.importance <= COLLECTION_IMPORTANCE_MAX
        ):
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-importance",
                    path=col.file_path,
                    message=(
                        f"Invalid collection importance '{col.importance}'. "
                        f"Allowed: integer from {COLLECTION_IMPORTANCE_MIN} to {COLLECTION_IMPORTANCE_MAX}."
                    ),
                )
            )

    for proj in repo.projects:
        if not is_valid_slug(proj.id):
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-id",
                    path=proj.file_path,
                    message=f"Project id '{proj.id}' must be lowercase kebab-case.",
                )
            )
        if proj.id in project_by_id:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="duplicate-id",
                    path=proj.file_path,
                    message=f"Duplicate project id '{proj.id}' (already defined in {project_by_id[proj.id]}).",
                )
            )
        else:
            project_by_id[proj.id] = proj.file_path

        folder_name = Path(proj.dir_path).name
        if folder_name != proj.id:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="project-folder-mismatch",
                    path=proj.file_path,
                    message=f"Project id '{proj.id}' does not match directory name '{folder_name}'.",
                )
            )

        if proj.status not in PROJECT_STATUSES:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="invalid-enum",
                    path=proj.file_path,
                    message=f"Invalid project status '{proj.status}'. Allowed: {', '.join(sorted(PROJECT_STATUSES))}.",
                )
            )

    entity_lookup = {
        "note": note_by_id,
        "collection": collection_by_id,
        "project": project_by_id,
    }

    def validate_prose(body: str, path: str, *, code_override: str | None = None, context: str = "") -> None:
        def error(code: str, message: str) -> None:
            diagnostics.append(Diagnostic(level="error", code=code_override or code, path=path, message=context + message))

        for link in extract_wikilinks(body):
            bucket = entity_lookup.get(link.kind)
            if bucket is None:
                error("invalid-wikilink-kind", f"Wikilink '{link.raw}' uses unknown entity kind '{link.kind}'.")
            elif link.target_id not in bucket:
                error("broken-wikilink", f"Wikilink '{link.raw}' targets nonexistent {link.kind} '{link.target_id}'.")
        for citekey in extract_citations(body):
            if citekey not in repo.references:
                error("missing-reference", f"Citation '@{citekey}' was not found in references.bib.")

    # 2. Note relationships, inline wikilinks, and citations
    prereq_graph: dict[str, list[str]] = {}
    for note in repo.notes:
        prereq_graph[note.id] = list(note.prerequisites)

        for field_name, targets in (("prerequisites", note.prerequisites), ("related", note.related)):
            for target_id in targets:
                if target_id == note.id:
                    diagnostics.append(
                        Diagnostic(
                            level="error",
                            code="self-reference",
                            path=note.file_path,
                            message=f"Note '{note.id}' cannot reference itself in '{field_name}'.",
                        )
                    )
                elif target_id not in note_by_id:
                    diagnostics.append(
                        Diagnostic(
                            level="error",
                            code="broken-link",
                            path=note.file_path,
                            message=f"Note '{note.id}' references unknown note '{target_id}' in '{field_name}'.",
                        )
                    )

        for link in extract_wikilinks(note.body):
            bucket = entity_lookup.get(link.kind)
            if bucket is None:
                diagnostics.append(
                    Diagnostic(
                        level="error",
                        code="invalid-wikilink-kind",
                        path=note.file_path,
                        message=f"Wikilink '{link.raw}' uses unknown entity kind '{link.kind}'.",
                    )
                )
            elif link.target_id not in bucket:
                diagnostics.append(
                    Diagnostic(
                        level="error",
                        code="broken-wikilink",
                        path=note.file_path,
                        message=f"Wikilink '{link.raw}' targets nonexistent {link.kind} '{link.target_id}'.",
                    )
                )

        all_cites = list(note.references) + extract_citations(note.body)
        seen_missing_cites: set[str] = set()
        for citekey in all_cites:
            if citekey not in repo.references and citekey not in seen_missing_cites:
                seen_missing_cites.add(citekey)
                diagnostics.append(
                    Diagnostic(
                        level="error",
                        code="missing-reference",
                        path=note.file_path,
                        message=f"Citation '@{citekey}' was not found in references.bib.",
                    )
                )

    prereq_cycle = _find_cycle(prereq_graph)
    if prereq_cycle is not None:
        first_path = note_by_id.get(prereq_cycle[0], "notes")
        diagnostics.append(
            Diagnostic(
                level="error",
                code="prerequisite-cycle",
                path=first_path,
                message=f"Cyclic note prerequisites detected: {' -> '.join(prereq_cycle)}.",
            )
        )

    # 3. Collection items validation
    for col in repo.collections:
        seen_urns: set[str] = set()
        for item in col.items:
            if item.kind not in {"note", "project"}:
                diagnostics.append(
                    Diagnostic(
                        level="error",
                        code="invalid-collection-item",
                        path=col.file_path,
                        message=f"Collection item '{item.ref}' has unsupported kind '{item.kind}' (expected 'note' or 'project').",
                    )
                )
                continue
            if item.target_id not in entity_lookup[item.kind]:
                diagnostics.append(
                    Diagnostic(
                        level="error",
                        code="broken-collection-ref",
                        path=col.file_path,
                        message=f"Collection '{col.id}' references nonexistent {item.kind} '{item.target_id}'.",
                    )
                )
            if item.urn in seen_urns:
                diagnostics.append(
                    Diagnostic(
                        level="warning",
                        code="duplicate-collection-item",
                        path=col.file_path,
                        message=f"Collection '{col.id}' lists '{item.urn}' more than once.",
                    )
                )
            seen_urns.add(item.urn)

        prose_parts = [
            p for p in (
                col.overview,
                *(part for lesson in col.lessons for part in
                  (lesson.body, lesson.objective, lesson.answer, lesson.resources)),
                *(it.note for it in col.items),
            )
            if p
        ]
        if prose_parts:
            validate_prose("\n\n".join(prose_parts), col.file_path)

    # 4. Project links, roadmaps, stages DAG, and presentation checks
    authored_course_ids = {
        course.id
        for school in (repo.curriculum.schools if repo.curriculum else ())
        for course in school.courses
        if not course.is_outline and is_valid_slug(course.id)
    }
    authored_lessons = {
        f"{col.id}/{lesson.id}"
        for col in repo.collections if col.id in authored_course_ids
        for lesson in col.lessons if is_valid_slug(lesson.id)
    }
    for proj in repo.projects:
        if proj.roadmap is not None:
            roadmap_path = f"{proj.dir_path}/roadmap.yaml"
            seen_milestones: set[str] = set()

            def roadmap_error(message: str) -> None:
                diagnostics.append(Diagnostic(
                    level="error", code="invalid-project-roadmap", path=roadmap_path, message=message,
                ))

            for milestone in proj.roadmap.milestones:
                if milestone.id in seen_milestones:
                    roadmap_error(f"Duplicate milestone id '{milestone.id}'.")
                for dep in milestone.depends_on:
                    if dep not in seen_milestones or dep == milestone.id:
                        roadmap_error(f"Milestone '{milestone.id}' must depend only on earlier milestones (got '{dep}').")
                seen_milestones.add(milestone.id)
                if milestone.lesson is not None and milestone.lesson not in authored_lessons:
                    roadmap_error(
                        f"Milestone '{milestone.id}' lesson '{milestone.lesson}' must name an authored "
                        "curriculum lesson as course-id/lesson-id."
                    )
                validate_prose(
                    milestone.objective, roadmap_path, code_override="invalid-project-roadmap",
                    context=f"Milestone '{milestone.id}' objective: ",
                )
                validate_prose(milestone.body, milestone.file_path, code_override="invalid-project-roadmap")

        for note_id in proj.notes:
            if note_id not in note_by_id:
                diagnostics.append(
                    Diagnostic(
                        level="error",
                        code="broken-link",
                        path=proj.file_path,
                        message=f"Project '{proj.id}' links to unknown note '{note_id}'.",
                    )
                )

        for citekey in proj.references:
            if citekey not in repo.references:
                diagnostics.append(
                    Diagnostic(
                        level="error",
                        code="missing-reference",
                        path=proj.file_path,
                        message=f"Project '{proj.id}' references unknown BibTeX key '{citekey}'.",
                    )
                )

        stage_graph: dict[str, list[str]] = {}
        for stage_name, stage in proj.stages.items():
            stage_graph[stage_name] = list(stage.depends_on)
            for dep in stage.depends_on:
                if dep == stage_name:
                    diagnostics.append(
                        Diagnostic(
                            level="error",
                            code="stage-self-dependency",
                            path=proj.file_path,
                            message=f"Stage '{stage_name}' cannot depend on itself.",
                        )
                    )
                elif dep not in proj.stages:
                    diagnostics.append(
                        Diagnostic(
                            level="error",
                            code="unknown-stage-dependency",
                            path=proj.file_path,
                            message=f"Stage '{stage_name}' depends on undefined stage '{dep}'.",
                        )
                    )

        stage_cycle = _find_cycle(stage_graph)
        if stage_cycle is not None:
            diagnostics.append(
                Diagnostic(
                    level="error",
                    code="stage-cycle",
                    path=proj.file_path,
                    message=f"Project '{proj.id}' has cyclic stage dependencies: {' -> '.join(stage_cycle)}.",
                )
            )

        if proj.presentation is not None:
            for req_stage in proj.presentation.requires_stages:
                if req_stage not in proj.stages:
                    diagnostics.append(
                        Diagnostic(
                            level="error",
                            code="unknown-presentation-stage",
                            path=proj.file_path,
                            message=f"Presentation requires undefined stage '{req_stage}'.",
                        )
                    )
            entry_path = repo.paths.root / proj.dir_path / proj.presentation.entry
            if not entry_path.is_file():
                diagnostics.append(
                    Diagnostic(
                        level="error",
                        code="missing-presentation-entry",
                        path=proj.file_path,
                        message=f"Presentation entry '{proj.presentation.entry}' does not exist in {proj.dir_path}.",
                    )
                )
            else:
                try:
                    resolved = entry_path.resolve()
                    rel_path = resolved.relative_to(repo.paths.root).as_posix()
                    text = resolved.read_text(encoding="utf-8")
                    _, body, err = parse_frontmatter(text)
                except (OSError, RuntimeError, ValueError) as exc:
                    diagnostics.append(Diagnostic(
                        level="error", code="invalid-presentation-entry", path=proj.file_path,
                        message=f"Cannot read presentation entry '{proj.presentation.entry}': {exc}",
                    ))
                else:
                    validate_prose(text if err else body, rel_path)

    # 5. Optional site.yaml home curation checks
    if repo.site is not None:
        project_obj_by_id = {p.id: p for p in repo.projects}
        seen_home_projects: set[str] = set()
        for proj_id in repo.site.home.projects:
            if proj_id in seen_home_projects:
                diagnostics.append(
                    Diagnostic(
                        level="warning",
                        code="duplicate-site-entry",
                        path=repo.site.file_path,
                        message=f"site.yaml home.projects lists '{proj_id}' more than once.",
                    )
                )
                continue
            seen_home_projects.add(proj_id)
            proj_obj = project_obj_by_id.get(proj_id)
            if proj_obj is None:
                diagnostics.append(
                    Diagnostic(
                        level="error",
                        code="broken-site-ref",
                        path=repo.site.file_path,
                        message=f"site.yaml home.projects references nonexistent project '{proj_id}'.",
                    )
                )
                continue
            if not proj_obj.featured:
                diagnostics.append(Diagnostic(
                    level="warning", code="hidden-featured-project", path=repo.site.file_path,
                    message=f"Project '{proj_id}' has featured: false and will not appear on Home.",
                ))
            if proj_obj.presentation is None:
                diagnostics.append(
                    Diagnostic(
                        level="warning",
                        code="unpresentable-featured-project",
                        path=repo.site.file_path,
                        message=f"Featured project '{proj_id}' has no presentation section and will not appear on Home.",
                    )
                )
            if proj_obj.status != "active":
                diagnostics.append(
                    Diagnostic(
                        level="warning",
                        code="inactive-featured-project",
                        path=repo.site.file_path,
                        message=f"Featured project '{proj_id}' has status '{proj_obj.status}' (expected 'active').",
                    )
                )

        seen_home_collections: set[str] = set()
        for col_id in repo.site.home.collections:
            if col_id in seen_home_collections:
                diagnostics.append(
                    Diagnostic(
                        level="warning",
                        code="duplicate-site-entry",
                        path=repo.site.file_path,
                        message=f"site.yaml home.collections lists '{col_id}' more than once.",
                    )
                )
                continue
            seen_home_collections.add(col_id)
            if col_id not in collection_by_id:
                diagnostics.append(
                    Diagnostic(
                        level="error",
                        code="broken-site-ref",
                        path=repo.site.file_path,
                        message=f"site.yaml home.collections references nonexistent collection '{col_id}'.",
                    )
                )

    level_order = {"error": 0, "warning": 1}
    diagnostics.sort(key=lambda d: (level_order[d.level], d.path, d.code, d.message))
    return diagnostics
