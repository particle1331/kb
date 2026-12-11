---
name: epub-to-pdf
description: Convert a local EPUB to a polished reading PDF with a clickable table of contents, bookmarks, generous side margins, and properly scaled figures.
---

# EPUB to PDF

Use the bundled converter and print stylesheet rather than assembling a new
conversion pipeline for every book. The default is US Letter with black text,
red accents, and neutral gray callouts. The converter leaves the EPUB untouched.
It supports reflowable EPUB 2 and 3, not DRM-protected or fixed-layout books.

## Convert

Use the provided local EPUB path. If none is specified and more than one EPUB is
plausible, ask which one to convert. Run `convert.py` from this skill's directory
or pass its path explicitly; relative **book** paths are resolved from the shell's
working directory.

From the Atlas repository root:

```sh
uv run --script .opencode/skills/epub-to-pdf/convert.py ".tmp/book.epub"
```

The default output is `.tmp/book.pdf` for this example. Pass a second path to
choose a different destination, or `--force` when replacement was requested.

The converter uses WeasyPrint, which needs Pango 1.44+ and system fonts.
On macOS, install Pango with `brew install pango`. If Python cannot find the
Homebrew libraries, set `DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix)/lib"` for
the conversion. On Debian/Ubuntu, the `uv` environment can use the system's
`libpango-1.0-0`, `libpangoft2-1.0-0`, `fontconfig`, and `fonts-dejavu-core`
packages. If the Python packages are already available, `python3 convert.py`
also works. Keep dependencies separate from Atlas's project environment.
If setup is blocked, report the missing dependency rather than using a
lower-quality fallback without asking.

## Verify and report

1. Use `uv run at pdf info OUTPUT.pdf` and `uv run at pdf outline OUTPUT.pdf` to
   check the page count and bookmark destinations. Spot-check that the printed
   TOC matches the destinations.
2. Render a few representative pages if a PDF renderer is available: the cover,
   contents, a chapter opening, and a page with a tall or wide figure. Look for
   clipped text, distorted figures, separated captions, and extra blank pages.
   With Poppler, for example, `pdftoppm -f 5 -l 5 -r 110 -png -singlefile`
   takes the PDF path and an output prefix. Inspect any converter warnings
   rather than assuming they are harmless.
3. Link the PDF and report any known conversion limitations. Keep the input and
   output local; do not publish or commit the book.
