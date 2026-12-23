# 4 · The (?) guide and release

**Outcome:** From any Atlas page, a single click on **(?)** immediately beside the light/dark toggle answers “What should I do next?” Closing it restores the exact place in the lesson, notebook or source file.

## Final one-page UX guide — proposed user-facing copy

---

# How to use Atlas

**Choose a question. Try an answer. Leave yourself a next step.**

### 1 · Start or resume

On **Home → Continue learning**, pick any school. Each remembers its own place. Under **Curriculum**, skim a course’s abstracts, then open a lesson for the walkthrough and exercise. **Board** shows what’s up next, underway, ready for review or done.

**First visit?** Try *ML101 → One training step*. Predict which tensors and weights change before you run the code.

### 2 · Work with your tutor

In your AI chat with this repository open, try:

> Resume ML101. I have 20 minutes. Guide me one question at a time. Let me predict the result before showing code.

Ask **Teach** for an explanation, **Guide** for hints, **Investigate** for an experiment, **Examine** for a quiz, **Review** for feedback, or **Explore** to follow a tangent.

### 3 · Keep what you learn

Use **Notes** for ideas and derivations, **Projects** for reproducible experiments. In the terminal, `kb dump` captures a rough thought. A short note under `notes/misc/` makes a useful gist.

### 4 · Make returning easy

Tell your repo assistant:

> Record what I worked out, any hints I needed, and one concrete next question. Refresh Atlas.

The site displays saved progress. The **activity grid** counts sessions. **Coverage** counts finished lessons. **Mastery** reflects what you demonstrated independently. *Unassessed* just means you haven’t checked yet.

**Coming back after a break?** Pick the most interesting next question. There’s nothing to catch up on.

---

## UI and implementation contract

- [ ] Use the copy above as the starting point for a single maintained, semantic guide fragment, e.g. `kb/guide.html` included as package data. Embed the same fragment at build time in both page types; no remote fetch, controller service, or duplicated guide text. It should also work in a freshly generated single-project view and over `file://`. Verify the packaging configuration and installed-package path.
- [ ] Render as one native `<dialog>` with a visible title, `aria-labelledby`, a fixed-size close control and a constrained reading width. One short page, no carousel, wizard or required onboarding. Permit natural vertical scrolling at small heights and high zoom. Use Atlas typography, light/dark colors and clear focus styles. Keep the body under about 250 words. Use one compact layout on desktop, stack on narrow screens.
- [ ] `kb/site_theme.py` and `kb/presenter.py`: insert one fixed-size circular **?** button, accessible name and tooltip “How to use Atlas”, immediately before `.quarto-color-scheme-toggle` inside `.quarto-navbar-tools`. Insert after the existing copy badge logic and outside its `wikiTarget` condition. Order on detail pages: **copy link · (?) · theme**. Ensure the control is present on Home, listings and mobile layouts, not duplicated by repeated theme initialization.
- [ ] `kb/source_explorer.py`: the standalone viewer has its own `#themeToggleBtn`. Place the same control immediately before it. Share the dialog, behavior and copy. Avoid colliding with preview toggles or source shortcuts. Preserve the selected file, hash, notebook preview and scroll.
- [ ] Open with click, Enter or Space. Move focus into the dialog, keep keyboard navigation inside, close via explicit × or Escape, and return focus to the opener. Preserve page scroll and search/filter input. No global `?` key interception. No navigation, theme change, clipboard write or layout shift on opening. Respect the existing no-resize interaction rule.
- [ ] Confirm exact visible labels against the shipped UI and tutor contract. The guide must tell the truth about the read-only site: prompt an editing-capable repo assistant to save, or use the CLI. In the final “Make returning easy” block include a compact manual fallback, `kb learn log --help` then `kb build`. Avoid exposing implementation-only features. Keep technical reference details in README.

## Release walkthrough

1. From a clean full build, verify Home, Curriculum/Board, a course, a notebook, a project and its Source Explorer. Repeat for `kb show <existing-project-id> --no-open` from a clean fixture. Each has exactly one accessible **(?)** next to theme, identical guide text, working dismissal, and no broken local resources.
2. Test both themes, 320 px width, desktop, 200% zoom, keyboard-only navigation, and long page scroll. Verify neighboring controls retain their boxes and still work. Confirm no clipping, lost source selection or focus escaping into a background search field. Add focused tests in `tests/test_presenter.py` and `tests/test_source_explorer.py` for integration; verify interaction in a browser.
3. Without reading developer docs, use the guide to start a 20-minute lesson, request a hint, log an actual result, refresh, find the same next action and explain why that activity did not automatically award mastery. If any step needs private knowledge, revise the guide or the UI.
4. Run the integrated checks in [00-start-here.md](00-start-here.md). Finish with a short user handoff pointing to **(?)** and lesson 1 of the starting course, rather than a second manual.
