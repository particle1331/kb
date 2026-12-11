# /// script
# requires-python = ">=3.11"
# dependencies = ["weasyprint==62.3", "pydyf==0.11.0", "lxml", "pillow"]
# ///
"""Convert a local, reflowable EPUB to a reading PDF."""

import argparse
import math
import os
import posixpath
import re
import shutil
import stat
import sys
from collections import Counter
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.parse import unquote, urlsplit
from zipfile import BadZipFile, ZipFile

from lxml import etree, html
from PIL import Image


class ConversionError(Exception):
    pass


@dataclass
class Entry:
    label: str
    href: str = ""
    children: list = field(default_factory=list)


@dataclass
class Section:
    path: str
    node: etree._Element
    title: str
    anchors: dict = field(default_factory=dict)
    replaced: bool = False


EPUB_HTML = {"application/xhtml+xml", "text/html"}
HEADINGS = {f"h{i}" for i in range(1, 7)}
FRONT = {"cover", "titlepage", "halftitlepage", "copyright-page", "dedication"}
KINDS = FRONT | {"part", "index"}
DROP = {
    "base",
    "script",
    "style",
    "link",
    "meta",
    "iframe",
    "frame",
    "embed",
    "applet",
    "source",
    "template",
}
FONT_OBFUSCATION = {
    "http://www.idpf.org/2008/embedding",
    "http://ns.adobe.com/pdf/enc#RC",
}
SVG_REF = re.compile(r"url\(\s*(['\"]?)#([^)'\"\s]+)\1\s*\)")


def extract(source, root):
    with ZipFile(source) as book:
        for info in book.infolist():
            name = info.orig_filename
            path = PurePosixPath(name)
            if (
                not path.parts
                or path.is_absolute()
                or ".." in path.parts
                or "\\" in name
                or ":" in name
                or "\0" in name
                or stat.S_ISLNK(info.external_attr >> 16)
            ):
                raise ConversionError(f"Unsafe archive member: {name!r}")
            if info.flag_bits & 1:
                raise ConversionError("Encrypted ZIP members / DRM are not supported")
            dest = root.joinpath(*path.parts)
            if info.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with book.open(info) as data, dest.open("xb") as output:
                    shutil.copyfileobj(data, output)


def relative(base, href):
    """Resolve an EPUB URI to an archive member and a decoded fragment."""
    try:
        parsed = urlsplit(href.strip())
    except ValueError:
        return None
    path = unquote(parsed.path)
    if (
        parsed.scheme
        or parsed.netloc
        or path.startswith("/")
        or "\\" in path
        or ":" in path
        or "\0" in path
    ):
        return None
    if path:
        base = posixpath.normpath(posixpath.join(posixpath.dirname(base), path))
    if base in ("", ".", "..") or base.startswith("../"):
        return None
    return base, unquote(parsed.fragment)


def xml(path):
    return etree.parse(
        str(path),
        etree.XMLParser(no_network=True, resolve_entities=False, load_dtd=False),
    ).getroot()


def document(path):
    # EPUB XHTML defaults to UTF-8, whereas the HTML recovery parser does not.
    with path.open("rb") as stream:
        start = stream.read(4)
        stream.seek(0)
        encoding = (
            "UTF-16"
            if start.startswith((b"\xff\xfe", b"\xfe\xff", b"\x00<", b"<\x00"))
            else "UTF-8"
        )
        root = html.parse(
            stream, html.HTMLParser(encoding=encoding, no_network=True)
        ).getroot()
    if root is None:
        raise ConversionError(f"Empty EPUB document: {path.name!r}")
    return root


def text(node):
    return " ".join("".join(node.itertext()).split())


def semantics(node):
    return set(
        " ".join(
            node.get(key, "") for key in ("epub:type", "data-type", "role", "class")
        ).split()
    )


def check_restrictions(root):
    if any(
        (root / "META-INF" / name).exists() for name in ("rights.xml", "license.lcpl")
    ):
        raise ConversionError("DRM-protected EPUBs are not supported")
    encryption = root / "META-INF/encryption.xml"
    if encryption.exists():
        # Known obfuscated fonts can be ignored: the print theme uses its own fonts.
        records = xml(encryption).findall(".//{*}EncryptedData")
        for record in records:
            method = record.find("{*}EncryptionMethod")
            resource = record.find("{*}CipherData/{*}CipherReference")
            uri = (
                relative("", resource.get("URI", "")) if resource is not None else None
            )
            if (
                method is None
                or method.get("Algorithm") not in FONT_OBFUSCATION
                or not uri
                or Path(uri[0]).suffix.lower()
                not in {".otf", ".ttf", ".woff", ".woff2"}
            ):
                raise ConversionError("Encrypted resources / DRM are not supported")
    for name in ("com.apple.ibooks.display-options.xml", "display-options.xml"):
        options = root / "META-INF" / name
        if options.exists() and any(
            node.get("name") == "fixed-layout" and text(node).lower() == "true"
            for node in xml(options).iterfind(".//{*}option")
        ):
            raise ConversionError("Fixed-layout EPUBs are not supported")


def nav_entries(node):
    for item in node.findall("li"):
        label = next((child for child in item if child.tag in ("a", "span")), None)
        if label is not None:
            children = [
                entry
                for sub in item
                if sub.tag in ("ol", "ul")
                for entry in nav_entries(sub)
            ]
            yield Entry(text(label), label.get("href", ""), children)


def ncx_entries(node):
    for point in node.findall("{*}navPoint"):
        content = point.find("{*}content")
        label = " ".join(point.findtext("{*}navLabel/{*}text", "").split())
        yield Entry(
            label,
            content.get("src", "") if content is not None else "",
            list(ncx_entries(point)),
        )


def standalone_contents(body, navigation):
    # A heading or navigation structure alone can be replaced; preserve prose
    # and illustrations even when a document is also used as the EPUB nav.
    def only_navigation(node):
        if node is navigation or node.tag in DROP:
            return True
        if node.tag == "nav" and semantics(node) & {
            "landmarks",
            "page-list",
            "doc-landmarks",
            "doc-pagelist",
        }:
            return True
        if node.tag in HEADINGS:
            return True
        if node.tag not in {"body", "div", "section", "article", "header", "main"}:
            return False
        return not (node.text or "").strip() and all(
            not (child.tail or "").strip() and only_navigation(child)
            for child in node
            if isinstance(child.tag, str)
        )

    return navigation is not None and only_navigation(body)


def legacy_contents(body):
    # EPUB 2 guide TOCs commonly use an HTML list or a series of linked lines.
    links = body.xpath(".//a[@href]")
    if (
        links
        and all(
            not word.strip()
            for word in body.xpath(
                ".//text()[not(ancestor::a or ancestor::h1 or "
                "ancestor::h2 or ancestor::h3)]"
            )
        )
        and not body.xpath(".//img | .//svg | .//object")
    ):
        return body
    return None


def add_class(node, value):
    classes = node.get("class", "").split()
    if value not in classes:
        node.set("class", " ".join([*classes, value]))


def prepare(path, doc, number, is_cover, navigation=None):
    body = doc.find("body")
    if body is None:
        body = etree.Element("body")
    replaced = standalone_contents(body, navigation)
    kind = "cover" if is_cover else ""
    current = body
    while not kind:
        kinds = KINDS & semantics(current)
        if kinds:
            kind = next(name for name in sorted(kinds))
            break
        children = [node for node in current if isinstance(node.tag, str)]
        if len(children) != 1:
            break
        current = children[0]

    section = Section(path, body, doc.findtext("head/title") or "", replaced=replaced)
    if replaced:
        return section

    for node in list(body.iterdescendants()):
        if (
            isinstance(node.tag, str)
            and node.tag in DROP
            and node.getparent() is not None
        ):
            node.drop_tree()

    original_body_id = body.get("id")
    prefix = f"epub-{number}"
    body.tag = "section"
    body.set("id", prefix)
    add_class(body, "epub-section")
    if kind:
        add_class(body, kind)
    if not body.get("lang"):
        lang = body.get("xml:lang") or doc.get("lang") or doc.get("xml:lang")
        if lang:
            body.set("lang", lang)
    section.anchors[""] = body
    for name in (original_body_id, doc.get("id")):
        if name:
            section.anchors[name] = body

    for i, node in enumerate(body.iter()):
        if not isinstance(node.tag, str):
            continue
        for key in tuple(node.attrib):
            if key in {
                "style",
                "srcset",
                "background",
                "data-outline",
                "data-outline-level",
                "data-running",
                "hidden",
                "download",
                "rel",
                "action",
                "formaction",
            } or key.startswith("on"):
                del node.attrib[key]
        if node is body:
            continue
        name = node.attrib.pop("name", None) if node.tag == "a" else None
        original = node.get("id") or node.get("xml:id") or name
        if original:
            node.set("id", f"{prefix}-a{i}")
            for alias in (original, name, node.attrib.pop("xml:id", None)):
                if alias:
                    section.anchors.setdefault(alias, node)
    return section


def headings(section):
    for node in section.node.iterdescendants():
        if node.tag not in HEADINGS or not text(node):
            continue
        ancestors = list(node.iterancestors())
        if any(
            parent.tag in {"figure", "nav", "aside", "table", "blockquote"}
            or "figure" in semantics(parent)
            for parent in ancestors
        ):
            continue
        for parent in ancestors:
            match = next(
                (
                    token
                    for token in sorted(semantics(parent))
                    if re.fullmatch(r"sect[1-5]", token)
                ),
                None,
            )
            if match:
                level = int(match[-1])
                node.tag = f"h{level + 1}"
                add_class(node, f"section-{level}")
                break
        yield node


def set_outline(node, label, level):
    if node.get("data-outline") is None:
        node.set("data-outline", label)
        node.set("data-outline-level", str(min(6, level)))


def make_contents(rows):
    nav = etree.Element(
        "nav",
        {"class": "contents-page", "id": "contents", "aria-label": "Table of contents"},
    )
    etree.SubElement(nav, "p", {"class": "eyebrow"}).text = "Table of contents"
    heading = etree.SubElement(nav, "h1", {"class": "toc-heading"})
    heading.text = "Contents"
    set_outline(heading, "Contents", 1)
    if rows:
        listing = etree.SubElement(nav, "ol")
        for label, target, depth in rows:
            row = etree.SubElement(
                listing, "li", {"class": f"toc-row toc-level-{min(6, depth)}"}
            )
            child = etree.SubElement(row, "span" if target is None else "a")
            if target is not None:
                child.set("href", "#" + target.get("id"))
            child.text = label
    return nav


def svg_size(node):
    viewbox = node.get("viewBox") or node.get("viewbox") or ""
    for sizes in (
        [node.get(key, "").removesuffix("px") for key in ("width", "height")],
        re.split(r"[\s,]+", viewbox.strip())[2:4],
    ):
        try:
            dimensions = tuple(float(value) for value in sizes)
        except ValueError:
            continue
        if len(dimensions) == 2 and all(math.isfinite(n) and n > 0 for n in dimensions):
            return dimensions
    return None


@cache
def image_size(path):
    try:
        with Image.open(path) as image:
            width, height = image.size
            return (
                (height, width)
                if image.getexif().get(274) in (5, 6, 7, 8)
                else (width, height)
            )
    except (OSError, ValueError, Image.DecompressionBombError):
        try:
            node = xml(path)
            return svg_size(node) if etree.QName(node).localname == "svg" else None
        except (OSError, etree.XMLSyntaxError):
            return None


def rewrite(section, root, lookup, warnings):
    def svg_link(href):
        target = (
            section.anchors.get(unquote(href[1:])) if href.startswith("#") else None
        )
        return "#" + target.get("id") if target is not None else href

    for node in section.node.iter():
        if not isinstance(node.tag, str):
            continue
        in_svg = node.tag == "svg" or any(
            parent.tag == "svg" for parent in node.iterancestors()
        )
        href = node.get("href")
        if node.tag in {"a", "area"} and href is not None:
            target = lookup(section.path, href, section)
            if target is not None:
                node.set("href", "#" + target.get("id"))
            elif href.lower().startswith(("https://", "http://", "mailto:")):
                pass
            elif href.startswith("//") and not href.startswith("///"):
                node.set("href", "https:" + href)
            else:
                del node.attrib["href"]
                warnings["unresolved or unsupported hyperlink(s)"] += 1

        size = svg_size(node) if node.tag == "svg" else None
        attr = (
            ("href" if "href" in node.attrib else "xlink:href")
            if in_svg and node.tag in {"image", "use"}
            else (
                "src" if node.tag == "img" else "data" if node.tag == "object" else None
            )
        )
        if attr and attr in node.attrib:
            uri = node.get(attr)
            reference = relative(section.path, uri)
            path = root / reference[0] if reference else None
            if in_svg and uri.startswith("#"):
                node.set(attr, svg_link(uri))
            elif path is not None and path.is_file():
                node.set(attr, path.as_uri())
                if node.tag in {"img", "object"}:
                    size = image_size(path)
            else:
                del node.attrib[attr]
                warnings["missing or non-local resource(s)"] += 1

        if in_svg:
            for key, value in list(node.attrib.items()):
                if "url(" in value:
                    node.set(
                        key,
                        SVG_REF.sub(lambda m: f"url({svg_link('#' + m[2])})", value),
                    )
            if node.tag not in {"a", "image", "use"}:
                for key in ("href", "xlink:href"):
                    if node.get(key, "").startswith("#"):
                        node.set(key, svg_link(node.get(key)))

        if node.tag in {"img", "object"}:
            node.attrib.pop("width", None)
            node.attrib.pop("height", None)
        if (
            size
            and min(size) > 0
            and not ("emoji" in semantics(node) and node.tag == "img")
        ):
            width, height = size
            height_limit = 666 if "cover" in semantics(section.node) else 535
            width_pt = min(479.5, height_limit * (width / height), width * 0.75)
            if width_pt > 0:
                node.set("style", f"width:{width_pt:.4f}pt;height:auto")


def book_html(root, fallback_title):
    check_restrictions(root)
    container = xml(root / "META-INF/container.xml")
    rootfile = container.find(".//{*}rootfile")
    package = (
        relative("", rootfile.get("full-path", "")) if rootfile is not None else None
    )
    if package is None:
        raise ConversionError("No valid package path in META-INF/container.xml")
    opf_path = package[0]
    opf = xml(root / opf_path)
    spine = opf.find("{*}spine")
    if spine is None or not spine.findall("{*}itemref"):
        raise ConversionError("EPUB package has no reading spine")

    metadata = opf.findall("{*}metadata/{*}meta")
    if any(
        (node.get("property") == "rendition:layout" and text(node) == "pre-paginated")
        or (
            node.get("name") == "fixed-layout"
            and node.get("content", "").lower() == "true"
        )
        for node in metadata
    ) or any(
        "rendition:layout-pre-paginated" in item.get("properties", "").split()
        for item in spine
    ):
        raise ConversionError("Fixed-layout EPUBs are not supported")

    items = {node.get("id"): node for node in opf.findall("{*}manifest/{*}item")}
    guide = {}
    for node in opf.findall("{*}guide/{*}reference"):
        ref = relative(opf_path, node.get("href", ""))
        if ref:
            guide[node.get("type")] = ref[0]
    nav_path = guide.get("toc")
    epub3_nav = False
    for item in items.values():
        if "nav" in item.get("properties", "").split():
            reference = relative(opf_path, item.get("href", ""))
            if reference:
                nav_path, epub3_nav = reference[0], True
            break
    entries, navigation = [], None
    entries_base = nav_path
    cover_path = guide.get("cover")
    nav_doc = (
        document(root / nav_path) if nav_path and (root / nav_path).is_file() else None
    )
    nav_body = nav_doc.find("body") if nav_doc is not None else None
    if nav_body is not None:
        navigation = next(
            (
                node
                for node in nav_body.iter("nav")
                if semantics(node) & {"toc", "doc-toc"}
            ),
            None,
        )
        if cover_path is None:
            for landmark in nav_body.iter("nav"):
                if "landmarks" in semantics(landmark):
                    link = next(
                        (a for a in landmark.iter("a") if "cover" in semantics(a)), None
                    )
                    ref = (
                        relative(nav_path, link.get("href", ""))
                        if link is not None
                        else None
                    )
                    if ref:
                        cover_path = ref[0]
                        break
    if epub3_nav and navigation is not None:
        entries = [
            entry
            for node in navigation
            if node.tag in {"ol", "ul"}
            for entry in nav_entries(node)
        ]
    if not entries:
        ncx = items.get(spine.get("toc"))
        if ncx is None:
            ncx = next(
                (
                    item
                    for item in items.values()
                    if item.get("media-type") == "application/x-dtbncx+xml"
                ),
                None,
            )
        if ncx is not None:
            ref = relative(opf_path, ncx.get("href", ""))
            if ref and (root / ref[0]).is_file():
                ncx_path = ref[0]
                nav_map = xml(root / ncx_path).find(".//{*}navMap")
                if nav_map is not None:
                    entries = list(ncx_entries(nav_map))
                    entries_base = ncx_path
    if not epub3_nav and navigation is None and nav_body is not None:
        navigation = legacy_contents(nav_body)

    sections, by_path = [], {}
    for number, itemref in enumerate(spine.findall("{*}itemref"), 1):
        idref = itemref.get("idref")
        item = items.get(idref)
        if item is None:
            raise ConversionError(f"Spine item {idref!r} is missing from the manifest")
        ref = relative(opf_path, item.get("href", ""))
        if ref is None:
            raise ConversionError(f"Spine item {idref!r} has no local document path")
        path = ref[0]
        media = item.get("media-type")
        if path == nav_path and nav_doc is not None:
            doc = nav_doc
        elif media in EPUB_HTML:
            doc = document(root / path)
        elif media == "image/svg+xml" and (root / path).is_file():
            doc = html.document_fromstring(
                "<html><body><figure></figure></body></html>"
            )
            etree.SubElement(
                doc.find(".//figure"),
                "img",
                src=(root / path).as_uri().rsplit("/", 1)[-1],
            )
        else:
            raise ConversionError(f"Unsupported spine document {path!r} ({media})")
        section = prepare(
            path,
            doc,
            number,
            path == cover_path,
            navigation if path == nav_path else None,
        )
        sections.append(section)
        by_path.setdefault(path, section)

    warnings = Counter()
    contents = etree.Element("nav", id="contents")

    def lookup(base, href, current=None):
        result = relative(base, href)
        if result is None:
            return None
        path, fragment = result
        section = (
            current
            if current is not None and current.path == path
            else by_path.get(path)
        )
        if section is None:
            return contents if path == nav_path else None
        if section.replaced:
            return contents
        return section.anchors.get(fragment)

    rows, running = [], {}

    def add_entries(entries, depth=1):
        for entry in entries:
            target = lookup(entries_base, entry.href) if entry.href else None
            if target is not None and target is not contents and entry.label:
                rows.append((entry.label, target, depth))
                set_outline(target, entry.label, depth)
                parent = next(
                    (
                        node
                        for node in target.iterancestors("section")
                        if "epub-section" in semantics(node)
                    ),
                    target,
                )
                running.setdefault(parent, entry.label)
            elif entry.children and entry.label:
                rows.append((entry.label, None, depth))
            elif entry.href and target is None:
                warnings["unresolved TOC destination(s)"] += 1
            add_entries(entry.children, depth + 1)

    add_entries(entries)
    use_headings = not any(target is not None for _, target, _ in rows)
    if use_headings:
        rows.clear()
    for section in sections:
        if section.replaced:
            continue
        section_headings = list(headings(section))
        if section_headings:
            add_class(section_headings[0], "opening")
        running_label = running.get(section.node) or (
            text(section_headings[0]) if section_headings else section.title
        )
        if "cover" in semantics(section.node):
            running_label = "Cover"
        section.node.set("data-running", running_label or Path(section.path).stem)
        if use_headings:
            stack = []
            for heading in section_headings or [section.node]:
                level = int(heading.tag[1]) if heading.tag in HEADINGS else 1
                while stack and stack[-1] >= level:
                    stack.pop()
                stack.append(level)
                label = (
                    section.node.get("data-running")
                    if heading is section.node
                    else text(heading)
                )
                if not heading.get("id"):
                    heading.set("id", f"{section.node.get('id')}-heading-{len(rows)}")
                rows.append((label, heading, len(stack)))
                set_outline(heading, label, len(stack))
        rewrite(section, root, lookup, warnings)

    if all(section.replaced for section in sections):
        raise ConversionError("EPUB spine contains only navigation")
    toc = make_contents(rows)
    title = next(
        (
            text(node)
            for node in metadata
            if node.get("property") == "dcterms:title" and text(node)
        ),
        None,
    )
    title = title or opf.findtext("{*}metadata/{*}title", "").strip() or fallback_title
    lang = opf.findtext("{*}metadata/{*}language", "").strip()
    master = etree.Element("html", {"lang": lang} if lang else {})
    head = etree.SubElement(master, "head")
    etree.SubElement(head, "meta", charset="utf-8")
    etree.SubElement(head, "title").text = title
    for author in opf.findall("{*}metadata/{*}creator"):
        etree.SubElement(head, "meta", name="author", content=text(author))
    body = etree.SubElement(master, "body")
    slot = next((i for i, section in enumerate(sections) if section.replaced), None)
    if slot is None:
        slot = next(
            (
                i
                for i, section in enumerate(sections)
                if not (FRONT & semantics(section.node))
            ),
            len(sections),
        )
    for i, section in enumerate(sections):
        if i == slot:
            body.append(toc)
        if not section.replaced:
            body.append(section.node)
    if slot == len(sections):
        body.append(toc)
    for reason, count in warnings.items():
        print(f"Warning: {count} {reason}", file=sys.stderr)
    return html.tostring(master, encoding="unicode", doctype="<!doctype html>")


def local_fetcher(*roots):
    from weasyprint import default_url_fetcher

    def fetch(url):
        parts = urlsplit(url)
        if parts.scheme == "file" and not parts.netloc:
            path = Path(unquote(parts.path)).resolve()
            if any(path.is_relative_to(root) for root in roots) and path.is_file():
                return default_url_fetcher(path.as_uri())
        raise ValueError(f"Blocked non-local resource: {url!r}")

    return fetch


def convert(source, output, force):
    from weasyprint import CSS, HTML

    stylesheet = Path(__file__).resolve().with_name("layout.css")
    with TemporaryDirectory(prefix="epub-to-pdf-") as directory:
        root = Path(directory).resolve()
        extract(source, root)
        master = book_html(root, source.stem)
        css = CSS(filename=stylesheet, url_fetcher=local_fetcher(stylesheet.parent))
        pdf = HTML(string=master, url_fetcher=local_fetcher(root)).render(
            stylesheets=[css]
        )
        with NamedTemporaryFile(
            dir=output.parent, prefix=".epub-to-pdf-", suffix=".pdf", delete=False
        ) as temp:
            stage = Path(temp.name)
        try:
            pdf.write_pdf(stage)
            if force:
                os.replace(stage, output)
            else:
                # No-clobber even if another process creates the output while rendering.
                try:
                    os.link(stage, output)
                except FileExistsError as exc:
                    raise ConversionError(
                        f"Output already exists: {output} (use --force to replace)"
                    ) from exc
        finally:
            stage.unlink(missing_ok=True)
    return len(pdf.pages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, metavar="INPUT.epub")
    parser.add_argument("output", nargs="?", type=Path, metavar="OUTPUT.pdf")
    parser.add_argument(
        "--force", action="store_true", help="replace an existing output"
    )
    args = parser.parse_args()
    source = args.input
    output = args.output if args.output is not None else source.with_suffix(".pdf")
    try:
        if source.resolve() == output.resolve() or (
            output.exists() and source.samefile(output)
        ):
            raise ConversionError("Input and output must be different files")
        if not output.parent.is_dir() or output.is_dir():
            raise ConversionError(f"Invalid output path: {output}")
        if not args.force and (output.exists() or output.is_symlink()):
            raise ConversionError(
                f"Output already exists: {output} (use --force to replace)"
            )
        pages = convert(source, output, args.force)
    except (
        ConversionError,
        BadZipFile,
        etree.LxmlError,
        OSError,
        ImportError,
        ValueError,
        NotImplementedError,
    ) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(f"Wrote {output} ({pages} pages)")


if __name__ == "__main__":
    main()
