"""One offline help dialog for Atlas's Quarto pages and standalone source viewer.

Embed ``GUIDE_MARKUP`` once in the body, ``GUIDE_CSS`` in a stylesheet or
``<style>``, and ``GUIDE_JS`` in a ``<script>`` (after the navbar copy-badge
logic, if present). The script waits for the DOM and inserts one button
immediately before ``[data-kb-guide-anchor]`` or, by default, the Quarto
navbar's theme toggle or ``#themeToggleBtn``.
"""

GUIDE_MARKUP = """\
<dialog id="kb-guide-dialog" aria-labelledby="kb-guide-title">
  <div class="kb-guide-heading">
    <h2 id="kb-guide-title">How to use Atlas</h2>
    <button class="kb-guide-close" type="button" aria-label="Close guide" autofocus>×</button>
  </div>
  <div class="kb-guide-steps" role="region" aria-label="Guide steps" tabindex="0">
    <p class="kb-guide-lede">Choose a question. Try an answer. Leave yourself a next step.</p>
    <div class="kb-guide-column">
      <section>
        <h3>1 · Start or resume</h3>
        <p>On <strong>Home → Continue learning</strong>, pick any topic. Each remembers its own place.
          In <strong>Curriculum</strong>, skim the abstracts, then open a lesson.
          The <strong>learning board</strong> shows what’s up next, underway, ready for review or done.</p>
        <p><strong>First visit?</strong> Try <em>ML101 → One training step</em>. Predict which
          tensors and weights change before you run the code.</p>
      </section>
      <section>
        <h3>2 · Work with your tutor</h3>
        <p>In your AI chat with this repository open, try:</p>
        <blockquote>Resume ML101. I have 20 minutes. Guide me one question at a time.
          Let me predict the result before showing code.</blockquote>
        <p>Ask <strong>Teach</strong> for an explanation, <strong>Guide</strong> for hints,
          <strong>Investigate</strong> for an experiment, <strong>Examine</strong> for a quiz,
          <strong>Review</strong> for feedback, or <strong>Explore</strong> to follow a tangent.</p>
      </section>
    </div>
    <div class="kb-guide-column">
      <section>
        <h3>3 · Keep what you learn</h3>
        <p>Use <strong>Notes</strong> for ideas and derivations. In <strong>Projects</strong>, follow
          engineering roadmaps or browse reproducible experiments. Use <code>kb dump</code> for
          rough thoughts and <code>notes/misc/</code> for short gists.</p>
      </section>
      <section>
        <h3>4 · Make returning easy</h3>
        <p>Ask your repo assistant: “Record what I worked out, any hints I needed, and one next question.
          Refresh Atlas.”</p>
        <p>Atlas is static; it can’t log sessions from the browser. To save manually, start with
          <code>kb learn log --help</code>, then run <code>kb build</code> after logging.</p>
        <p>The <strong>activity grid</strong> counts sessions. <strong>Coverage</strong> counts finished
          lessons. A <strong>Mastery</strong> label appears only after an independent demonstration.</p>
        <p><strong>Back after a break?</strong> Pick any next question.</p>
      </section>
    </div>
  </div>
</dialog>"""

GUIDE_CSS = """\
.kb-guide-trigger, #kb-guide-dialog .kb-guide-close {
  box-sizing: border-box;
  display: inline-grid;
  place-items: center;
  flex: none;
  width: var(--kb-guide-control-size, 2rem);
  height: var(--kb-guide-control-size, 2rem);
  margin: 0;
  padding: 0;
  border: 1px solid var(--kb-border-strong, var(--border-strong, #878787));
  border-radius: 50%;
  background: transparent;
  color: var(--kb-muted, var(--muted, #626262));
  font: 600 0.92rem/1 var(--kb-sans, var(--sans, system-ui));
  cursor: pointer;
}
.kb-guide-trigger {
  border-color: transparent;
}
.kb-guide-icon {
  box-sizing: border-box;
  display: grid;
  place-items: center;
  width: calc(var(--kb-guide-control-size, 2rem) / 2);
  height: calc(var(--kb-guide-control-size, 2rem) / 2);
  border: 1px solid var(--kb-border-strong, var(--border-strong, #878787));
  border-radius: 50%;
  font-size: 0.75em;
}
.kb-guide-trigger:is(:hover, :focus-visible) .kb-guide-icon,
#kb-guide-dialog .kb-guide-close:is(:hover, :focus-visible) {
  color: var(--kb-link, var(--link, #245fa8));
  background: var(--kb-surface, var(--bg-hover, #f7f7f7));
}
.kb-guide-trigger:focus-visible, #kb-guide-dialog :focus-visible {
  outline: 2px solid var(--kb-link, var(--link, #245fa8));
  outline-offset: 2px;
}
#kb-guide-dialog {
  --kb-guide-rule: var(--kb-border, var(--border, #dedede));
  --kb-guide-strong: var(--kb-fg-strong, var(--text-strong, #232323));
  --kb-guide-inset: clamp(1rem, 4vw, 1.5rem);
  box-sizing: border-box;
  width: min(46rem, calc(100% - 1.5rem));
  max-width: none;
  max-height: calc(100% - 1.5rem);
  max-height: calc(100dvh - 1.5rem);
  margin: auto;
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--kb-guide-rule);
  border-radius: 6px;
  background: var(--kb-bg, var(--bg, #fff));
  color: var(--kb-fg, var(--text, #333));
  font: 0.95rem/1.5 var(--kb-sans, var(--sans, system-ui));
}
#kb-guide-dialog[open] {
  display: flex;
  flex-direction: column;
}
#kb-guide-dialog::backdrop {
  background: rgba(12, 15, 20, 0.62);
}
#kb-guide-dialog .kb-guide-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  flex: none;
  padding: 0.65rem var(--kb-guide-inset);
  border-bottom: 1px solid var(--kb-guide-rule);
}
#kb-guide-dialog #kb-guide-title {
  margin: 0;
  padding: 0;
  border: 0;
  color: var(--kb-guide-strong);
  font-size: 1.3rem;
  font-weight: 550;
  line-height: 1.2;
}
#kb-guide-dialog .kb-guide-close {
  font-size: 1.15rem;
}
#kb-guide-dialog .kb-guide-steps {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem 1.5rem;
  min-height: 0;
  padding: 1rem var(--kb-guide-inset) 1.15rem;
  overflow-y: auto;
  overscroll-behavior: contain;
  overflow-wrap: anywhere;
}
#kb-guide-dialog .kb-guide-steps:focus-visible {
  outline-offset: -3px;
}
#kb-guide-dialog .kb-guide-column {
  display: grid;
  align-content: start;
  gap: 1rem;
}
#kb-guide-dialog .kb-guide-steps section {
  margin: 0;
}
#kb-guide-dialog .kb-guide-lede {
  grid-column: 1 / -1;
  color: var(--kb-muted, var(--muted, #626262));
}
#kb-guide-dialog h3 {
  margin: 0 0 0.35rem;
  color: var(--kb-accent-text, var(--accent-text, #b83b12));
  font-size: 1rem;
  font-weight: 600;
}
#kb-guide-dialog :is(p, blockquote) {
  margin: 0;
}
#kb-guide-dialog section > * + :is(p, blockquote) {
  margin-top: 0.45rem;
}
#kb-guide-dialog blockquote {
  padding: 0.25rem 0.65rem;
  border: 0;
  border-inline-start: 2px solid var(--kb-guide-rule);
  background: var(--kb-surface, var(--bg-subtle, #f7f7f7));
  color: inherit;
}
#kb-guide-dialog code {
  color: var(--kb-code-fg, var(--code-fg, #435063));
  font-family: var(--kb-mono, var(--mono, monospace));
  font-size: 0.85em;
}
@media (max-width: 36rem) {
  #kb-guide-dialog .kb-guide-steps {
    grid-template-columns: minmax(0, 1fr);
  }
}
"""

GUIDE_JS = """\
(function () {
  function initGuide() {
    const dialog = document.getElementById("kb-guide-dialog");
    const anchor = document.querySelector("[data-kb-guide-anchor]")
      || document.querySelector(".quarto-navbar-tools .quarto-color-scheme-toggle")
      || document.getElementById("themeToggleBtn");
    if (!dialog || !anchor || typeof dialog.showModal !== "function") return;

    let trigger = document.querySelector("[data-kb-guide-open]");
    if (!trigger) {
      const label = document.getElementById(dialog.getAttribute("aria-labelledby")).textContent.trim();
      trigger = document.createElement("button");
      trigger.type = "button";
      trigger.className = "kb-guide-trigger";
      trigger.setAttribute("data-kb-guide-open", "");
      trigger.setAttribute("aria-label", label);
      trigger.setAttribute("aria-haspopup", "dialog");
      trigger.setAttribute("aria-controls", dialog.id);
      trigger.title = label;
      const icon = document.createElement("span");
      icon.className = "kb-guide-icon";
      icon.setAttribute("aria-hidden", "true");
      icon.textContent = "?";
      trigger.append(icon);
    }
    if (anchor.previousElementSibling !== trigger) anchor.before(trigger);
    if (dialog.hasAttribute("data-kb-guide-ready")) return;
    dialog.setAttribute("data-kb-guide-ready", "");

    const close = dialog.querySelector(".kb-guide-close");
    const steps = dialog.querySelector(".kb-guide-steps");
    trigger.addEventListener("click", () => {
      if (dialog.open) return;
      dialog.showModal();
      steps.scrollTop = 0;
      close.focus({ preventScroll: true });
    });
    close.addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => {
      if (!dialog.open && trigger.isConnected) trigger.focus({ preventScroll: true });
    });
    dialog.addEventListener("keydown", (event) => {
      // Leave Escape to the native dialog. Cycle between Close and the scroll area.
      event.stopPropagation();
      if (event.key !== "Tab" || event.ctrlKey || event.metaKey || event.altKey) return;
      event.preventDefault();
      (document.activeElement === close ? steps : close).focus({ preventScroll: true });
    });
    // Backdrop events target the dialog. Don't scroll the underlying page.
    function guardScroll(event) {
      if (!steps.contains(event.target)) event.preventDefault();
    }
    dialog.addEventListener("wheel", guardScroll, { passive: false });
    dialog.addEventListener("touchmove", guardScroll, { passive: false });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initGuide, { once: true });
  } else {
    initGuide();
  }
})();
"""
