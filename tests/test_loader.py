import json

from kb.loader import parse_bibtex, parse_frontmatter, parse_notebook_note
from kb.schemas import extract_citations, extract_wikilinks


def test_parse_frontmatter_handles_crlf_and_body() -> None:
    raw = "---\r\nid: demo\r\ntitle: Demo Note\r\n---\r\n\r\nBody text.\r\n"
    meta, body, err = parse_frontmatter(raw)
    assert err is None
    assert meta == {"id": "demo", "title": "Demo Note"}
    assert body.strip() == "Body text."


def test_parse_frontmatter_rejects_missing_or_invalid_yaml() -> None:
    meta, _, err = parse_frontmatter("# No frontmatter here\n")
    assert meta is None
    assert err is not None

    meta2, _, err2 = parse_frontmatter("---\nid: [unclosed\n---\nbody\n")
    assert meta2 is None
    assert err2 is not None and "Invalid YAML" in err2


def test_extract_wikilinks_ignores_code_and_math() -> None:
    md = (
        "See [[eigenvalues]] and [[svd|SVD]] and [[project:svd-exploration]].\n\n"
        "Inline code `[[not-a-link]]` and inline math $x = [[a, b]]$ are ignored.\n\n"
        "```python\n"
        "arr = [[1, 2], [3, 4]]\n"
        "```\n\n"
        "$$\n"
        "M = [[0, 1]]\n"
        "$$\n"
    )
    links = extract_wikilinks(md)
    assert [(l.kind, l.target_id, l.alias) for l in links] == [
        ("note", "eigenvalues", None),
        ("note", "svd", "SVD"),
        ("project", "svd-exploration", None),
    ]


def test_extract_citations_skips_quarto_xrefs_and_code() -> None:
    md = (
        "Classic results [@strang2016linear; @trefethen1997numerical].\n"
        "Cross-refs like [@fig-spectrum] and @eq-svd are not BibTeX citations.\n"
        "Code `[@fake2020]` is ignored.\n"
    )
    assert extract_citations(md) == ["strang2016linear", "trefethen1997numerical"]


def test_parse_bibtex_handles_nested_braces_and_duplicates() -> None:
    bib = """
@book{boyd2004convex,
  title = {{Convex Optimization}},
  author = {Boyd, Stephen and Vandenberghe, Lieven},
  year = {2004}
}
@article{boyd2004convex,
  title = {Duplicate Key},
  year = {2005}
}
"""
    refs, diags = parse_bibtex(bib)
    assert "boyd2004convex" in refs
    assert refs["boyd2004convex"].title == "{Convex Optimization}"
    assert refs["boyd2004convex"].year == "2004"
    assert any(d.code == "duplicate-reference" for d in diags)


def test_parse_notebook_note_extracts_raw_frontmatter_and_fences_code_cells() -> None:
    nb = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {"kernelspec": {"language": "python"}},
        "cells": [
            {
                "cell_type": "raw",
                "metadata": {},
                "source": ["---\n", "id: demo-nb\n", "title: Demo NB\n", "---"],
            },
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": ["Connects to [[svd]] and cites [@boyd2004convex].\n"],
            },
            {
                "cell_type": "code",
                "execution_count": 1,
                "metadata": {},
                "source": ["M = [[1, 2], [3, 4]]\n", "print('eigenvalue_check')\n"],
                "outputs": [],
            },
        ],
    }
    meta, body, err = parse_notebook_note(json.dumps(nb))
    assert err is None
    assert meta == {"id": "demo-nb", "title": "Demo NB"}
    # Wikilink in markdown is extracted, while Python [[1, 2]] in code cell is fenced and ignored
    assert [(l.kind, l.target_id) for l in extract_wikilinks(body)] == [("note", "svd")]
    assert extract_citations(body) == ["boyd2004convex"]
    assert "eigenvalue_check" in body

    bad_nb = {"cells": [{"cell_type": "markdown", "source": ["# No raw frontmatter"]}]}
    meta2, _, err2 = parse_notebook_note(json.dumps(bad_nb))
    assert meta2 is None
    assert err2 is not None and "raw" in err2
