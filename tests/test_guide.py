from html.parser import HTMLParser

from kb.guide import GUIDE_MARKUP


class _GuideParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data: str) -> None:
        self.text.append(data)


def test_guide_is_a_single_static_page_with_one_close_control() -> None:
    parser = _GuideParser()
    parser.feed(GUIDE_MARKUP)

    [dialog] = [attrs for tag, attrs in parser.tags if tag == "dialog"]
    assert "open" not in dialog
    assert any(
        tag == "h2" and attrs.get("id") == dialog["aria-labelledby"]
        for tag, attrs in parser.tags
    )
    [button] = [attrs for tag, attrs in parser.tags if tag == "button"]
    assert button["aria-label"] == "Close guide"
    assert "autofocus" in button
    assert not any(tag in {"form", "link", "script", "iframe"} for tag, _ in parser.tags)
    assert sum(tag == "section" for tag, _ in parser.tags) == 4

    text = " ".join(" ".join(parser.text).split())
    assert len(text.split()) <= 250
    for phrase in (
        "Home → Continue learning",
        "Open curriculum for the full paths; the learning board",
        "ML101 → One training step",
        "AI chat with this repository open",
        "Atlas is static",
        "kb dump",
        "kb learn log --help",
        "kb build",
    ):
        assert phrase in text
