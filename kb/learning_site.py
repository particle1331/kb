"""Render the public learning projection as HTML fragments for Quarto.

The presenter supplies the page chrome and installs ``LEARNING_CSS`` once.
Lesson rows arrive in authored order; no session records are read or serialized.
"""

from __future__ import annotations

from datetime import date, timedelta
from html import escape
from itertools import zip_longest
from urllib.parse import quote

from kb.site_routes import lesson_filename

_PHASES = (
    ("up-next", "Up next"),
    ("working", "Working"),
    ("review", "Review"),
    ("done", "Done"),
)
_UP_NEXT_LIMIT = 3
_REVIEW_LIMIT = 3


def _text(value: str) -> str:
    # Keep inline fields inline even when the fragment goes into a QMD raw block.
    return escape(" ".join(value.split()))


def _lesson_href(row: dict, *, from_board: bool = False) -> str:
    course = quote(row["course_id"], safe="")
    base = "" if from_board else "curriculum/"
    return f"{base}{course}/{lesson_filename(row['lesson_id'])}"


def _wants_review(row: dict) -> bool:
    return row["needs_review"] or row["phase"] == "review"


def _display_date(day: date) -> str:
    return f"{day:%b} {day.day}, {day.year}"


def _render_activity(activity: dict[str, int], today: date) -> str:
    start = today - timedelta(weeks=52, days=today.weekday())
    months, weeks = [], []
    for week in range(53):
        monday = start + timedelta(weeks=week)
        # Month labels come from the first Monday in each month. Leave room for
        # the next label when the window starts near the end of a month.
        if monday.day <= 7 or (week == 0 and monday.day <= 21):
            last = " kb-learning-month-last" if week >= 51 else ""
            months.append(
                f'<span class="kb-learning-month{last}" style="grid-column:{week + 1}">'
                f'{monday:%b}</span>'
            )
        cells = []
        for offset in range(7):
            if (week == 52) and offset > today.weekday():
                cells.append('<span class="kb-learning-day kb-learning-day-future" aria-hidden="true"></span>')
                continue
            day = monday + timedelta(days=offset)
            iso = day.isoformat()
            count = activity.get(iso, 0)
            sessions = "session" if count == 1 else "sessions"
            is_today = day == today
            label = f"{'Today, ' if is_today else ''}{_display_date(day)}: {count} {sessions}"
            extra_class = " kb-learning-day-today" if is_today else ""
            accessible = f'role="img" aria-label="{label}"' if count or is_today else 'aria-hidden="true"'
            cells.append(
                f'<span class="kb-learning-day{extra_class}" data-level="{min(3, count)}" '
                f'data-date="{iso}" title="{label}" {accessible}></span>'
            )
        weeks.append('<div class="kb-learning-week">' + "".join(cells) + '</div>')

    legend = "".join(
        f'<span><i class="kb-learning-day" data-level="{level}" aria-hidden="true"></i>{label}</span>'
        for level, label in enumerate(("0", "1", "2", "3+"))
    )
    return f"""<section class="kb-learning-activity" aria-labelledby="kb-learning-activity-title">
  <h3 id="kb-learning-activity-title">Learning activity</h3>
  <p class="kb-learning-meta">{_display_date(start)} – {_display_date(today)}</p>
  <div class="kb-learning-scroll" tabindex="0" role="region" aria-label="Learning activity calendar">
    <div class="kb-learning-calendar" dir="ltr">
      <div class="kb-learning-weekdays" aria-hidden="true"><span>Mon</span><span>Wed</span><span>Fri</span></div>
      <div class="kb-learning-months" aria-hidden="true">{"".join(months)}</div>
      <div class="kb-learning-weeks">{"".join(weeks)}</div>
    </div>
  </div>
  <div class="kb-learning-legend">
    <span>Sessions per day:</span>{legend}
    <span><i class="kb-learning-day kb-learning-day-today" aria-hidden="true"></i>Today</span>
  </div>
</section>"""


def render_learning_home(state: dict) -> str:
    """Return the Continue learning, optional Review, and activity fragment."""
    if not state["schools"]:
        return ""

    blocks = []
    for school in state["schools"]:
        if school.get("tracks"):
            blocks.extend(_track_card(track) for track in school["tracks"])
            continue
        if row := school["next"]:
            title = _text(row["title"])
            action = _text(row["next_action"] or "") or title
            href = _lesson_href(row)
            detail = f'<p class="kb-learning-meta">{title}</p>' if action != title else ""
        else:
            href = f'curriculum/index.html#school-{quote(school["id"], safe="")}'
            action, detail = "Browse courses", ""
        blocks.append(
            f'<li><h3>{_text(school["title"])}</h3>'
            f'<a class="kb-learning-action" href="{href}">{action}</a>{detail}</li>'
        )

    review_rows = [row for row in state["lessons"].values() if _wants_review(row)]
    review = ""
    if review_rows:
        items = "".join(
            f'<li><a href="{_lesson_href(row)}">{_text(row["title"])}</a>'
            f'<span class="kb-learning-meta">{_text(row["course_title"])}</span></li>'
            for row in review_rows[:_REVIEW_LIMIT]
        )
        review = f"""<section class="kb-learning-review" aria-labelledby="kb-learning-review-title">
  <h3 id="kb-learning-review-title">Review</h3>
  <ul class="kb-learning-list">{items}</ul>
</section>"""

    return f"""<section class="kb-learning kb-learning-home" aria-labelledby="kb-learning-home-title">
  <div class="kb-learning-home-heading">
    <h2 id="kb-learning-home-title">Continue learning</h2>
    <a href="curriculum/board.html">learning board</a>
  </div>
  <ul class="kb-learning-list kb-learning-continue">{"".join(blocks)}</ul>
  {review}
  {_render_activity(state["activity"], date.fromisoformat(state["today"]))}
</section>"""


def _track_card(track: dict, *, from_curriculum: bool = False) -> str:
    row = track["next"]
    if row:
        action = "Continue" if row["phase"] != "up-next" else "Start"
        link = (f'<a class="kb-learning-action" href="{_lesson_href(row, from_board=from_curriculum)}">'
                f'{_text(row["title"])}</a>')
        detail = row["next_action"] or row["objective"]
    else:
        action, link, detail = "Complete", '<p>Track complete</p>', "All lessons in this track are done."
    return (
        f'<li class="kb-track-card" data-track="{_text(track["id"])}">'
        f'<p class="kb-learning-meta">{_text(track["title"])}</p>'
        f'<p class="kb-track-action">{action}</p>{link}'
        f'<p class="kb-learning-meta">{_text(detail)}</p>'
        f'<div class="kb-track-coverage"><progress aria-label="{_text(track["title"])} coverage" '
        f'max="{track["total"]}" value="{track["done"]}"></progress>'
        f'<span>{track["done"]} / {track["total"]} done</span></div></li>'
    )


def render_curriculum_tracks(school: dict, state: dict) -> str:
    """Two independent routes through canonical lessons, grouped by course."""
    tracks = school.get("tracks", [])
    if not tracks:
        return ""
    columns = []
    for track in tracks:
        groups: dict[str, list[tuple[int, dict]]] = {}
        upcoming = track["next"]
        for position, key in enumerate(track["lessons"], 1):
            row = state["lessons"][key]
            groups.setdefault(row["course_id"], []).append((position, row))
        outline = []
        for course_id, rows in groups.items():
            current = upcoming and upcoming["course_id"] == course_id
            done = sum(row["phase"] == "done" for _, row in rows)
            items = []
            for pos, row in rows:
                is_next = upcoming and (row["course_id"], row["lesson_id"]) == (upcoming["course_id"], upcoming["lesson_id"])
                status = "Next" if is_next else dict(_PHASES)[row["phase"]]
                items.append(
                    f'<li value="{pos}"{" class=kb-track-next" if is_next else ""}>'
                    f'<a href="{_lesson_href(row, from_board=True)}">{_text(row["title"])}</a>'
                    f'<small>{status}</small></li>'
                )
            outline.append(
                f'<details class="kb-track-group"{" open" if current else ""}>'
                f'<summary>{_text(rows[0][1]["course_title"])}'
                f'<span>{done} / {len(rows)} done</span></summary>'
                f'<ol>{"".join(items)}</ol></details>'
            )
        columns.append(
            f'<section id="track-{_text(school["id"])}-{_text(track["id"])}">'
            f'<h3>{_text(track["title"])}</h3><p class="kb-learning-meta">{_text(track["description"])}</p>'
            f'<ul class="kb-learning-list">{_track_card(track, from_curriculum=True)}</ul>'
            f'{"".join(outline)}</section>'
        )
    return ('<div class="kb-learning"><p>Move through both tracks at your own pace. '
            'Each track keeps its own next lesson.</p><div class="kb-track-columns">'
            + "".join(columns) + '</div></div>')


def render_track_navigation(state: dict, course_id: str, lesson_id: str) -> str:
    key = f"{course_id}/{lesson_id}"
    for school in state["schools"]:
        for track in school.get("tracks", []):
            if key not in track["lessons"]:
                continue
            position = track["lessons"].index(key)
            links = []
            for offset, label, rel in ((-1, "← Previous in track", "prev"), (1, "Next in track →", "next")):
                index = position + offset
                if 0 <= index < len(track["lessons"]):
                    row = state["lessons"][track["lessons"][index]]
                    links.append(f'<a rel="{rel}" href="../{_lesson_href(row, from_board=True)}">'
                                 f'<small>{label}</small>{_text(row["title"])}</a>')
            href = f'../index.html#track-{_text(school["id"])}-{_text(track["id"])}'
            if position + 1 == len(track["lessons"]):
                links.append(f'<a rel="up" href="{href}">Return to track overview →</a>')
            return (f'<p class="kb-track-position"><a href="{href}">{_text(track["title"])}</a>'
                    f' · {position + 1} of {track["total"]}</p>'
                    '<nav class="kb-lesson-sequence" aria-label="Track sequence">' + "".join(links) + '</nav>')
    return ""


def _interleave_courses(rows: list[dict]) -> list[dict]:
    courses: dict[str, list[dict]] = {}
    for row in rows:
        courses.setdefault(row["course_id"], []).append(row)
    return [row for group in zip_longest(*courses.values()) for row in group if row is not None]


def _board_card(row: dict, *, sortable: bool = False) -> str:
    title = _text(row["title"])
    question = row.get("question")
    subtitle = f'<span class="kb-learning-meta">{_text(question)}</span>' if question else ""
    review = (
        '<span class="kb-learning-review-flag">Review suggested</span>'
        if row["needs_review"] and row["phase"] != "review" else ""
    )
    controls = ""
    if sortable:
        controls = f"""<span class="kb-learning-order-controls" data-order-controls hidden>
  <span data-drag draggable="true" aria-hidden="true" title="Drag to reorder">⠿</span>
  <button type="button" data-move="-1" aria-label="Move {title} up" title="Move up">↑</button>
  <button type="button" data-move="1" aria-label="Move {title} down" title="Move down">↓</button>
</span>"""
    key = f'{row["course_id"]}/{row["lesson_id"]}'
    return (
        f'<li class="kb-learning-card" data-lesson="{escape(key)}" data-school="{escape(row["school_id"])}" '
        f'data-course="{escape(row["course_id"])}">'
        f'<a class="kb-learning-card-link" href="{_lesson_href(row, from_board=True)}">'
        f'<span class="kb-learning-card-title">{title}</span>{subtitle}'
        f'<span class="kb-learning-meta">{_text(row["course_title"])}</span>'
        f'{review}</a>{controls}</li>'
    )


def render_learning_board(state: dict) -> str:
    """Return the body of ``curriculum/board.qmd`` (not its front matter)."""
    rows = list(state["lessons"].values())
    schools = "".join(
        f'<option value="{escape(school["id"])}">{_text(school["title"])}</option>'
        for school in state["schools"]
    )
    courses = {}
    for row in rows:
        courses.setdefault(row["course_id"], (row["school_id"], row["course_title"]))
    course_options = "".join(
        f'<option value="{escape(course)}" data-school="{escape(school)}">{_text(title)}</option>'
        for course, (school, title) in courses.items()
    )

    columns = []
    for phase, title in _PHASES:
        lane_rows = [row for row in rows if row["phase"] == phase]
        reset = extra = ""
        sortable = phase == "up-next" and len(lane_rows) > 1
        if sortable:
            if "queue" in state:
                lane_rows = [state["lessons"][key] for key in state["queue"]
                             if state["lessons"][key]["phase"] == phase]
            else:
                lane_rows = _interleave_courses(lane_rows)
            reset = """<button class="kb-learning-reset-order" type="button" data-reset-order hidden
      aria-label="Reset queue order" title="Reset queue order">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M3 12a9 9 0 1 1 2.6 6.4M3 4v8h8"/>
      </svg>
    </button>"""
        cards = [_board_card(row, sortable=sortable) for row in lane_rows]
        if phase == "up-next":
            always, rest = cards[:_UP_NEXT_LIMIT], cards[_UP_NEXT_LIMIT:]
            extra = (
                f'<details data-more{" hidden" if not rest else ""}>'
                '<summary>More upcoming lessons</summary>'
                f'<ul class="kb-learning-list" data-overflow>{"".join(rest)}</ul></details>'
            )
            cards = always
        columns.append(f"""<section class="kb-learning-lane" data-phase="{phase}"
    aria-labelledby="kb-learning-lane-{phase}">
  <div class="kb-learning-lane-heading">
    <h2 id="kb-learning-lane-{phase}">{title}</h2>
    {reset}
  </div>
  <p class="kb-learning-meta" data-empty{" hidden" if cards else ""}>No lessons here.</p>
  <ul class="kb-learning-list" data-cards>{"".join(cards)}</ul>
  {extra}
</section>""")

    return f"""<div class="kb-learning kb-learning-board" id="kb-learning-board">
  <p class="kb-learning-breadcrumb"><a href="./index.html">← Curriculum</a></p>
  <div class="kb-learning-filters" data-filters hidden>
    <label>Topic<select name="school"><option value="">All topics</option>{schools}</select></label>
    <label>Course<select name="course"><option value="">All courses</option>{course_options}</select></label>
  </div>
  <p class="visually-hidden" role="status"></p>
  <div class="kb-learning-lanes">{"".join(columns)}</div>
</div>
{_BOARD_SCRIPT}"""


def render_course_learning(state: dict, course_id: str) -> str:
    """Summarize the coverage of authored lessons, not mastery."""
    rows = [row for row in state["lessons"].values() if row["course_id"] == course_id]
    if not rows:
        return ""
    done = sum(row["phase"] == "done" for row in rows)
    return (
        '<p class="kb-learning kb-learning-course">'
        f'<progress aria-label="Coverage" max="{len(rows)}" value="{done}"></progress>'
        f'<span>{done} of {len(rows)} done</span></p>'
    )


def render_lesson_learning(state: dict, course_id: str, lesson_id: str) -> str:
    """Show recorded mastery and review flags, not a default unassessed label."""
    row = state["lessons"].get(f"{course_id}/{lesson_id}")
    if row is None:
        return ""
    mastery = row["mastery"]
    mastery_html = ""
    if mastery and mastery != "Unassessed":
        detail = []
        if evidence := row["evidence_type"]:
            detail.append(_text(evidence.replace("-", " ").replace("_", " ").capitalize()))
        if assessed := row["mastery_date"]:
            day = date.fromisoformat(assessed)
            detail.append(f'<time datetime="{day.isoformat()}">{_display_date(day)}</time>')
        mastery_html = f'<span>Mastery: <strong>{_text(mastery)}</strong>'
        if detail:
            mastery_html += ' <span class="kb-learning-meta">· ' + " · ".join(detail) + '</span>'
        mastery_html += '</span>'
    review = '<span class="kb-learning-review-flag">Review suggested</span>' if _wants_review(row) else ""
    if not mastery_html and not review:
        return ""
    return f'<p class="kb-learning kb-learning-lesson">{mastery_html}{review}</p>'


# Filters live in the URL; a custom Up next order lives only in browser storage.
# The default order, links and expansion all work without scripting.
_BOARD_SCRIPT = r"""<script>
(() => {
  const board = document.getElementById("kb-learning-board");
  const status = board.querySelector("[role=status]");
  const filters = board.querySelector("[data-filters]");
  const school = filters.querySelector("[name=school]");
  const course = filters.querySelector("[name=course]");
  const courseOptions = [...course.options];
  const lanes = [...board.querySelectorAll("[data-phase]")].map(lane => ({
    element: lane,
    cards: [...lane.querySelectorAll("[data-lesson]")],
    list: lane.querySelector("[data-cards]"),
    empty: lane.querySelector("[data-empty]"),
    more: lane.querySelector("[data-more]"),
    overflow: lane.querySelector("[data-overflow]"),
  }));
  if (!lanes.some(lane => lane.cards.length)) return;

  const upcoming = lanes.find(lane => lane.more);
  const defaultOrder = upcoming.cards;
  const reset = upcoming.element.querySelector("[data-reset-order]");
  const storageKey = `kb-up-next-order:${location.pathname}`;

  function hasCustomOrder() {
    return upcoming.cards.some((card, index) => card !== defaultOrder[index]);
  }

  function applyOrder(ordered) {
    // Reorder only the selected slots; filtered-out or newly added cards stay put.
    const subset = new Set(ordered);
    let index = 0;
    upcoming.cards = upcoming.cards.map(card => subset.has(card) ? ordered[index++] : card);
  }

  function restoreOrder() {
    try {
      const keys = JSON.parse(localStorage.getItem(storageKey));
      if (!Array.isArray(keys)) return;
      const ranks = new Map(keys.map((key, index) => [key, index]));
      applyOrder(defaultOrder.filter(card => ranks.has(card.dataset.lesson)).sort(
        (a, b) => ranks.get(a.dataset.lesson) - ranks.get(b.dataset.lesson)
      ));
    } catch (_) { /* Storage may be unavailable or invalid. */ }
  }

  function saveOrder() {
    try {
      if (hasCustomOrder()) {
        localStorage.setItem(storageKey, JSON.stringify(upcoming.cards.map(card => card.dataset.lesson)));
      } else {
        localStorage.removeItem(storageKey);
      }
    } catch (_) { /* Keep the order for this visit. */ }
  }

  function updateCourseOptions(wanted) {
    course.replaceChildren(...courseOptions.filter(option =>
      !option.value || !school.value || option.dataset.school === school.value
    ));
    course.value = [...course.options].some(option => option.value === wanted) ? wanted : "";
  }

  function updateBoard() {
    let total = 0;
    for (const lane of lanes) {
      const {cards, list, empty, more, overflow} = lane;
      const matches = lane.visible = cards.filter(card =>
        (!school.value || card.dataset.school === school.value)
        && (!course.value || card.dataset.course === course.value)
      );
      if (more) {
        list.replaceChildren(...matches.slice(0, __UP_NEXT_LIMIT__));
        overflow.replaceChildren(...matches.slice(__UP_NEXT_LIMIT__));
        more.hidden = matches.length <= __UP_NEXT_LIMIT__;
      } else {
        list.replaceChildren(...matches);
      }
      empty.hidden = matches.length !== 0;
      total += matches.length;
    }
    if (reset) {
      const matches = upcoming.visible;
      matches.forEach((card, index) => {
        card.querySelector('[data-move="-1"]').setAttribute("aria-disabled", index === 0);
        card.querySelector('[data-move="1"]').setAttribute("aria-disabled", index === matches.length - 1);
      });
      reset.setAttribute("aria-disabled", !hasCustomOrder());
    }
    return `${total} ${total === 1 ? "lesson" : "lessons"}`;
  }

  function moveCard(card, to, control) {
    const reordered = [...upcoming.visible];
    const from = reordered.indexOf(card);
    if (from === -1 || to < 0 || to >= reordered.length || to === from) return;
    reordered.splice(from, 1);
    reordered.splice(to, 0, card);
    applyOrder(reordered);
    saveOrder();
    // Keep the moved item reachable when it crosses the preview boundary.
    if (to >= __UP_NEXT_LIMIT__) upcoming.more.open = true;
    updateBoard();
    control?.focus();
    const title = card.querySelector(".kb-learning-card-title").textContent;
    status.textContent = `${title} moved to position ${to + 1} of ${reordered.length}.`;
  }

  function enableReordering() {
    restoreOrder();
    for (const card of defaultOrder) {
      card.setAttribute("data-sortable", "");
      card.querySelector("[data-order-controls]").hidden = false;
    }
    reset.hidden = false;
    reset.addEventListener("click", () => {
      if (!hasCustomOrder()) return;
      upcoming.cards = defaultOrder;
      saveOrder();
      updateBoard();
      status.textContent = "Default Up next order restored.";
    });
    upcoming.element.addEventListener("click", event => {
      const control = event.target.closest("[data-move]");
      if (!control || control.getAttribute("aria-disabled") === "true") return;
      const card = control.closest("[data-sortable]");
      moveCard(card, upcoming.visible.indexOf(card) + Number(control.dataset.move), control);
    });

    let dragged, target;
    function clearTarget() {
      target?.removeAttribute("data-drop");
      target = null;
    }
    function endDrag() {
      clearTarget();
      dragged?.removeAttribute("data-dragging");
      dragged = null;
    }
    upcoming.element.addEventListener("dragstart", event => {
      const grip = event.target.closest("[data-drag]");
      if (!grip) return;
      if (upcoming.visible.length < 2) {
        event.preventDefault();
        return;
      }
      dragged = grip.closest("[data-sortable]");
      event.dataTransfer.setData("text/plain", dragged.dataset.lesson);
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setDragImage(dragged, dragged.offsetWidth / 2, 12);
      dragged.setAttribute("data-dragging", "");
    });
    upcoming.element.addEventListener("dragover", event => {
      if (!dragged) return;
      const over = event.target.closest("[data-sortable]");
      if (target !== over) clearTarget();
      if (!over || over === dragged) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "move";
      const cards = upcoming.visible;
      over.dataset.drop = cards.indexOf(over) < cards.indexOf(dragged) ? "before" : "after";
      target = over;
    });
    upcoming.element.addEventListener("dragleave", event => {
      if (target && !target.contains(event.relatedTarget)) clearTarget();
    });
    upcoming.element.addEventListener("dragend", endDrag);
    upcoming.element.addEventListener("drop", event => {
      const over = event.target.closest("[data-sortable]");
      if (!dragged || !over || over === dragged) return;
      event.preventDefault();
      const card = dragged;
      endDrag();
      moveCard(card, upcoming.visible.indexOf(over));
    });
  }

  function restoreFilters() {
    const params = new URLSearchParams(location.search);
    const wantedSchool = params.get("school") || "";
    school.value = [...school.options].some(option => option.value === wantedSchool) ? wantedSchool : "";
    updateCourseOptions(params.get("course") || "");
    status.textContent = updateBoard();
  }

  filters.addEventListener("change", event => {
    if (event.target === school) updateCourseOptions(course.value);
    status.textContent = updateBoard();
    const url = new URL(location.href);
    for (const select of [school, course]) {
      if (select.value) url.searchParams.set(select.name, select.value);
      else url.searchParams.delete(select.name);
    }
    try { history.replaceState(history.state, "", url); } catch (_) { /* Restricted file URLs. */ }
  });
  window.addEventListener("popstate", restoreFilters);
  if (reset) enableReordering();
  restoreFilters();
  filters.hidden = false;
})();
</script>""".replace("__UP_NEXT_LIMIT__", str(_UP_NEXT_LIMIT))


LEARNING_CSS = r"""
.kb-learning {
  overflow-wrap: anywhere;
}
.kb-learning [hidden] {
  display: none !important;
}
.kb-learning .kb-learning-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.kb-learning .kb-learning-meta {
  margin: 0;
  color: var(--kb-muted);
  font-size: 0.85rem;
}
.kb-learning-home {
  margin: 0 0 2rem;
}
.kb-learning-home-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.25rem 1rem;
  border-bottom: 1px solid var(--kb-border);
  padding-bottom: 0.5rem;
}
.kb-learning-home-heading h2,
.kb-learning-lane h2 {
  margin: 0;
  padding: 0;
  border: 0;
}
.kb-learning-home-heading h2 {
  font-size: 1.35rem;
}
.kb-learning-home-heading a,
.kb-learning-breadcrumb {
  font-size: 0.875rem;
}
.kb-learning-continue {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 1.2rem;
}
.kb-learning-continue li {
  padding: 0.65rem 0;
  border-bottom: 1px solid var(--kb-border);
}
.kb-track-columns {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1.5rem;
  margin-block: 1.25rem;
}
.kb-track-columns h3 {
  margin-top: 0;
  font-size: 1.2rem;
}
.kb-track-card {
  padding: 1rem !important;
  background: var(--kb-surface);
  border: 1px solid var(--kb-border);
}
.kb-learning-continue {
  row-gap: 1rem;
  margin-top: 0.85rem !important;
}
.kb-track-action {
  margin: 0.7rem 0 0;
  font-size: 0.75rem;
  color: var(--kb-muted);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
.kb-track-coverage {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin-top: 1rem;
  color: var(--kb-muted);
  font-size: 0.8rem;
}
.kb-track-coverage progress {
  flex: 1;
  min-width: 0;
  height: 0.35rem;
  accent-color: var(--kb-link);
}
.kb-track-group {
  border-bottom: 1px solid var(--kb-border);
}
.kb-track-group summary {
  padding-block: 0.8rem;
  cursor: pointer;
  font-size: 0.9rem;
}
.kb-track-group summary span {
  display: block;
  margin-left: 1rem;
  color: var(--kb-muted);
  font-size: 0.78rem;
}
.kb-track-group ol {
  padding-left: 1.8rem;
}
.kb-track-group li {
  padding: 0.45rem 0.3rem;
  font-size: 0.88rem;
}
.kb-track-group li small {
  display: block;
  color: var(--kb-muted);
}
.kb-track-next {
  background: var(--kb-surface);
}
.kb-track-position {
  margin-top: 2rem;
  font-size: 0.85rem;
  color: var(--kb-muted);
}
@media (max-width: 767.98px) {
  .kb-track-columns { grid-template-columns: minmax(0, 1fr); }
}
.kb-learning-continue h3,
.kb-learning-activity h3,
.kb-learning-review h3 {
  margin: 0 0 0.2rem;
  font-size: 0.93rem;
}
.kb-learning-action {
  display: inline-block;
  margin: 0.1rem 0;
  font-weight: 500;
  line-height: 1.4;
}
.kb-learning-activity,
.kb-learning-review {
  margin-top: 1rem;
}
.kb-learning-review li {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0.1rem 0.65rem;
  margin-top: 0.25rem;
  font-size: 0.9rem;
}

.kb-learning-activity {
  --kb-learning-size: 0.67rem;
  --kb-learning-gap: 0.23rem;
  --kb-learning-0: var(--kb-border);
  --kb-learning-1: color-mix(in srgb, var(--kb-link) 34%, var(--kb-surface));
  --kb-learning-2: color-mix(in srgb, var(--kb-link) 68%, var(--kb-surface));
  --kb-learning-3: var(--kb-link);
}
.kb-learning-scroll {
  max-width: 100%;
  width: max-content;
  overflow-x: auto;
  direction: rtl; /* At narrow widths the scrollport opens on the newest week. */
  margin-top: 0.45rem;
  margin-inline: auto;
}
.kb-learning-calendar {
  width: max-content;
  display: grid;
  grid-template-columns: auto max-content;
  gap: var(--kb-learning-gap) 0.4rem;
  padding: 0.2rem 0.25rem;
}
.kb-learning-months,
.kb-learning-weeks {
  grid-column: 2;
  display: grid;
  grid-template-columns: repeat(53, var(--kb-learning-size));
  gap: var(--kb-learning-gap);
}
.kb-learning-months {
  grid-row: 1;
}
.kb-learning-months,
.kb-learning-weekdays {
  color: var(--kb-muted);
  font-size: 0.68rem;
  line-height: var(--kb-learning-size);
  white-space: nowrap;
}
.kb-learning-month-last {
  justify-self: end;
}
.kb-learning-weekdays,
.kb-learning-week {
  display: grid;
  grid-template-rows: repeat(7, var(--kb-learning-size));
  gap: var(--kb-learning-gap);
}
.kb-learning-weekdays {
  grid-area: 2 / 1;
}
.kb-learning-weekdays span:nth-child(2) {
  grid-row: 3;
}
.kb-learning-weekdays span:nth-child(3) {
  grid-row: 5;
}
.kb-learning-day {
  display: inline-block;
  width: var(--kb-learning-size);
  height: var(--kb-learning-size);
  border: 1px solid transparent;
  border-radius: 2px;
  vertical-align: middle;
}
.kb-learning-day[data-level="0"] { background: var(--kb-learning-0); }
.kb-learning-day[data-level="1"] { background: var(--kb-learning-1); }
.kb-learning-day[data-level="2"] { background: var(--kb-learning-2); }
.kb-learning-day[data-level="3"] { background: var(--kb-learning-3); }
.kb-learning-day-today {
  outline: 1px solid var(--kb-accent-text);
  outline-offset: 1px;
}
.kb-learning-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 0.15rem 0.7rem;
  margin: 0.25rem 0 0;
  color: var(--kb-muted);
  font-size: 0.75rem;
}
.kb-learning-legend i {
  margin-inline-end: 0.25rem;
}
.kb-learning [data-more] summary {
  color: var(--kb-link);
  cursor: pointer;
  font-size: 0.85rem;
  padding: 0.3rem 0;
}
.kb-learning summary:hover {
  text-decoration: underline;
}
.kb-learning summary:focus-visible {
  outline: 2px solid var(--kb-accent);
  outline-offset: 2px;
}
@media (forced-colors: active) {
  .kb-learning-day[data-level] { border-color: GrayText; }
  .kb-learning-day[data-level]:not([data-level="0"]) { background: Highlight; forced-color-adjust: none; }
  .kb-learning-day-today { outline-color: CanvasText; }
}

.kb-learning-filters,
.kb-learning-lanes {
  display: grid;
  gap: 0.75rem;
}
.kb-learning-filters {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  max-width: 34rem;
  margin-bottom: 1rem;
}
.kb-learning-filters label {
  color: var(--kb-muted);
  font-size: 0.85rem;
}
.kb-learning-filters select {
  display: block;
  width: 100%;
  margin-top: 0.25rem;
  padding: 0.4rem 0.5rem;
  color: var(--kb-fg);
  background: var(--kb-bg);
  border: 1px solid var(--kb-border-strong);
  border-radius: var(--kb-radius);
  font: inherit;
}
body.quarto-dark .kb-learning-filters select {
  color-scheme: dark;
}
.kb-learning-lanes {
  grid-template-columns: repeat(4, minmax(0, 1fr));
  align-items: start;
}
.kb-learning-lane {
  border-top: 2px solid var(--kb-border-strong);
  background: var(--kb-surface);
  border-radius: var(--kb-radius);
  padding: 0.65rem;
}
.kb-learning-lane-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.25rem;
  min-height: 1.6rem;
  margin-bottom: 0.5rem;
}
.kb-learning-lane h2 {
  font-size: 1rem;
}
.kb-learning-lane li + li {
  margin-top: 0.4rem;
}
.kb-learning-lane summary {
  margin-top: 0.25rem;
}
.kb-learning-reset-order {
  cursor: pointer;
}
.kb-learning-lane [data-sortable] {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
}
.kb-learning-order-controls {
  display: grid;
  align-self: center;
  margin-inline-end: 0.25rem;
}
.kb-learning-reset-order,
.kb-learning-order-controls > * {
  display: grid;
  place-items: center;
  width: 1.6rem;
  height: 1.6rem;
  padding: 0;
  border: 1px solid transparent;
  border-radius: var(--kb-radius);
  background: transparent;
  color: var(--kb-muted);
  line-height: 1;
  user-select: none;
}
.kb-learning-order-controls [data-drag] {
  cursor: grab;
}
.kb-learning-reset-order:not([aria-disabled="true"]):hover,
.kb-learning-order-controls button:not([aria-disabled="true"]):hover,
.kb-learning-order-controls [data-drag]:hover {
  border-color: var(--kb-border-strong);
  color: var(--kb-fg);
}
.kb-learning-order-controls [aria-disabled="true"],
.kb-learning-reset-order[aria-disabled="true"] {
  color: var(--kb-muted);
  opacity: 0.6;
  cursor: default;
}
.kb-learning [data-dragging] {
  opacity: 0.5;
}
.kb-learning [data-drop]::after {
  content: "";
  position: absolute;
  inset-inline: 0;
  border-top: 2px solid var(--kb-link);
  pointer-events: none;
}
.kb-learning [data-drop="before"]::after { top: -3px; }
.kb-learning [data-drop="after"]::after { bottom: -3px; }
@media (hover: none) {
  .kb-learning-order-controls [data-drag] { display: none; }
  .kb-learning-order-controls button { width: 2rem; height: 2rem; }
}
.kb-learning-card {
  background: var(--kb-bg);
  border: 1px solid var(--kb-border);
  border-radius: var(--kb-radius);
}
.kb-learning-card-link {
  display: grid;
  align-content: start;
  gap: 0.15rem;
  padding: 0.55rem;
  font-size: 0.9rem;
  text-decoration: none;
}
.kb-learning-card:hover,
.kb-learning-card:focus-within {
  border-color: var(--kb-border-strong);
}
.kb-learning-card-link:hover {
  text-decoration: none;
}
.kb-learning-card-link:hover .kb-learning-card-title {
  text-decoration: underline;
}
.kb-learning-review-flag {
  color: var(--kb-accent-text);
  font-size: 0.8rem;
}
.kb-learning-course {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  color: var(--kb-muted);
  font-size: 0.83rem;
  font-variant-numeric: tabular-nums;
}
.kb-learning-course progress {
  width: clamp(3rem, 10vw, 8rem);
  height: 0.32rem;
  border: 0;
  border-radius: 1rem;
  overflow: hidden;
  appearance: none;
  background: var(--kb-border);
}
.kb-learning-course progress::-webkit-progress-bar { background: var(--kb-border); }
.kb-learning-course progress::-webkit-progress-value { background: var(--kb-link); }
.kb-learning-course progress::-moz-progress-bar { background: var(--kb-link); }
.kb-learning-lesson {
  font-size: 0.9rem;
}
.kb-learning-lesson {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0.15rem 0.85rem;
}
@media (max-width: 850px) {
  .kb-learning-lanes { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 620px) {
  .kb-learning-continue { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 520px) {
  .kb-learning-filters,
  .kb-learning-lanes { grid-template-columns: minmax(0, 1fr); }
}
"""
