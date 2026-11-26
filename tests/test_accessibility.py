"""WCAG 2.1 AA accessibility smoke tests and HTML parser assertions."""

from html.parser import HTMLParser

from app.main import STATIC_DIR


class AccessibilityHTMLParser(HTMLParser):
    """Parse HTML and collect landmarks, headings, labels, and form controls."""

    def __init__(self) -> None:
        """Initialize parser collections for accessibility verification."""
        super().__init__()
        self.html_lang: str | None = None
        self.title_text: str = ""
        self.meta_description: str | None = None
        self.h1_count: int = 0
        self.in_title: bool = False
        self.landmarks: set[str] = set()
        self.labels: dict[str, str] = {}
        self.inputs: dict[str, dict[str, str]] = {}
        self.skip_links: list[dict[str, str]] = []
        self.live_regions: list[str] = []
        self.alert_roles: list[str] = []
        self.current_label_for: str | None = None

    def _process_metadata(self, tag: str, attrs: dict[str, str]) -> None:
        """Extract metadata, title, headings, and landmarks."""
        if tag == "html":
            self.html_lang = attrs.get("lang")
        elif tag == "title":
            self.in_title = True
        elif tag == "meta" and attrs.get("name") == "description":
            self.meta_description = attrs.get("content")
        elif tag == "h1":
            self.h1_count += 1
        elif tag in {"header", "main", "footer", "section", "nav"}:
            self.landmarks.add(tag)

    def _process_aria(self, tag: str, attrs: dict[str, str]) -> None:
        """Collect ARIA live announcements and error alerts."""
        if attrs.get("aria-live") == "polite":
            self.live_regions.append(attrs.get("id", tag))
        if attrs.get("role") == "alert":
            self.alert_roles.append(attrs.get("id", tag))

    def _process_controls(self, tag: str, attrs: dict[str, str]) -> None:
        """Extract form controls, labels, and skip links."""
        if tag == "a" and "main-content" in attrs.get("href", ""):
            self.skip_links.append(attrs)
        elif tag == "label" and "for" in attrs:
            self.current_label_for = attrs["for"]
        elif tag in {"input", "select", "textarea"} and "id" in attrs:
            self.inputs[attrs["id"]] = attrs

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Handle opening tags and dispatch to metadata, controls, or ARIA processor."""
        attr_dict = {k: v or "" for k, v in attrs}
        self._process_metadata(tag, attr_dict)
        self._process_controls(tag, attr_dict)
        self._process_aria(tag, attr_dict)

    def handle_data(self, data: str) -> None:
        """Collect text content inside titles and label elements."""
        if self.in_title:
            self.title_text += data.strip()
        if self.current_label_for:
            self.labels[self.current_label_for] = data.strip()
            self.current_label_for = None

    def handle_endtag(self, tag: str) -> None:
        """Handle closing tags to exit text collection contexts."""
        if tag == "title":
            self.in_title = False


def _verify_metadata_landmarks(parser: AccessibilityHTMLParser) -> None:
    """Verify document lang, title, description, h1 count, and landmarks."""
    assert parser.html_lang == "en"
    assert len(parser.title_text) > 0
    assert "Urban Air Quality" in parser.title_text
    assert parser.meta_description is not None
    assert len(parser.meta_description) > 20
    assert parser.h1_count == 1
    assert len(parser.skip_links) >= 1
    assert parser.skip_links[0].get("href") == "#main-content"
    assert {"header", "main", "footer", "section"}.issubset(parser.landmarks)


def _verify_form_and_aria_controls(
    parser: AccessibilityHTMLParser, content: str
) -> None:
    """Verify input-label pairings, live feedback, and alert containers."""
    assert len(parser.inputs) > 0
    for input_id in parser.inputs:
        assert (
            input_id in parser.labels or f'<label for="{input_id}"' in content
        ), f"Missing label for form input: {input_id}"
    assert len(parser.live_regions) >= 1
    assert len(parser.alert_roles) >= 1


def test_accessibility_smoke_parser() -> None:
    """Smoke test asserting HTML landmarks, lang, title, and form labels."""
    index_html = STATIC_DIR / "index.html"
    content = index_html.read_text(encoding="utf-8")

    parser = AccessibilityHTMLParser()
    parser.feed(content)

    _verify_metadata_landmarks(parser)
    _verify_form_and_aria_controls(parser, content)


def test_wcag_css_accessibility_requirements() -> None:
    """Ensure styles.css enforces focus indicators, reduced motion, and 44px touch targets."""
    css_content = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")

    assert ":focus-visible" in css_content
    assert "outline:" in css_content
    assert "min-height: 44px" in css_content or "min-height: 48px" in css_content
    assert "prefers-reduced-motion" in css_content
    assert "prefers-color-scheme" in css_content


def test_csp_safety_no_inline_scripts_or_styles() -> None:
    """Ensure index.html has zero inline styles and scripts are deferred."""
    index_content = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert 'style="' not in index_content
    assert "<script src=" in index_content
    assert "defer" in index_content
    assert "<script>" not in index_content


def test_js_security_no_innerhtml() -> None:
    """Ensure static/app.js strictly avoids innerHTML and uses textContent APIs."""
    js_content = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert ".innerHTML" not in js_content
    assert "textContent" in js_content


def test_cache_busting_and_fallback_notice_present() -> None:
    """Verify cache-busting version query string on assets and AI busy notice container."""
    html_content = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert 'href="/static/styles.css?v=' in html_content
    assert 'src="/static/app.js?v=' in html_content
    assert 'id="ai-notice"' in html_content
    assert "Live AI is busy right now" in html_content
