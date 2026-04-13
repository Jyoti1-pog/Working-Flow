from bs4 import BeautifulSoup
import re

# ─── Keyword lists ────────────────────────────────────────────────────────────

HERO_KEYWORDS = [
    "hero", "banner", "jumbotron", "landing", "above", "masthead",
    "intro", "welcome", "splash", "fold",
]

TRUST_KEYWORDS = [
    "testimonial", "review", "rating", "stars", "badge", "trust",
    "verified", "guarantee", "award", "certified", "partner",
    "as-seen", "featured", "press", "logo", "customers", "users",
    "happy", "satisfied", "social-proof",
]

# Navigation/utility texts that are NOT real CTAs
CTA_EXCLUDE = {
    "menu", "home", "about", "contact", "login", "sign in", "log in",
    "search", "×", "close", "skip", "back", "next", "previous",
    "read more", "learn more", "see more", "view all", "show all",
}

# Block-level element types we care about for above-fold detection
BLOCK_TYPES = {
    "header", "nav", "section", "div", "main", "article",
    "h1", "h2", "h3", "p", "img", "video", "form", "ul", "figure",
}


# ─── Helpers ──────────────────────────────────────────────────────────────────

def clean_text(text: str) -> str:
    """Normalise whitespace."""
    return re.sub(r"\s+", " ", text or "").strip()


def first_two_sentences(text: str) -> str:
    """Return no more than the first two sentences from a block of text."""
    text = clean_text(text)
    if not text:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(sentences[:2])


def css_selector(tag) -> str:
    """
    Generate the most specific, reasonably unique CSS selector for a tag.
    Preference: #id > tag.class > tag:nth-of-type(n) > tag
    """
    if tag.get("id"):
        return f"#{tag['id']}"
    classes = tag.get("class", [])
    if classes:
        return f"{tag.name}.{classes[0]}"
    parent = tag.find_parent()
    if parent:
        siblings = parent.find_all(tag.name, recursive=False)
        if len(siblings) > 1:
            idx = siblings.index(tag) + 1
            return f"{tag.name}:nth-of-type({idx})"
    return tag.name


# ─── Main extractor ───────────────────────────────────────────────────────────

def extract_page_content(html: str, url: str = "") -> dict:
    """
    Parse a landing page's raw HTML and return a structured JSON-ready dict
    matching the spec:

    {
      "hero_headline", "hero_subheadline",
      "primary_cta": {"text", "href"},
      "secondary_ctas": [...],
      "sections": [{"id", "heading", "body_summary"}, ...],   # max 6
      "trust_signals": [...],
      "existing_color_scheme": "...",
      "above_fold_elements": [...],
      # internal / compatibility fields kept:
      "url", "title", "meta_description"
    }
    """
    soup = BeautifulSoup(html, "lxml")

    # ── Title & meta description ───────────────────────────────────────────────
    title_tag = soup.find("title")
    title = clean_text(title_tag.get_text()) if title_tag else None

    meta_desc_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    if not meta_desc_tag:
        meta_desc_tag = soup.find("meta", attrs={"property": re.compile(r"og:description", re.I)})
    meta_description = (
        meta_desc_tag.get("content", "").strip() if meta_desc_tag else None
    )

    # ── Hero container (used by several extractors below) ─────────────────────
    hero_container = soup.find(
        lambda t: t.name in ("section", "div", "header")
        and any(k in " ".join(t.get("class", [])).lower() for k in HERO_KEYWORDS)
    )

    # ── Hero headline ─────────────────────────────────────────────────────────
    hero_headline = None

    if hero_container:
        hero_h = hero_container.find(["h1", "h2", "h3"])
        if hero_h:
            hero_headline = clean_text(hero_h.get_text())

    if not hero_headline:
        h1 = soup.find("h1")
        if h1:
            hero_headline = clean_text(h1.get_text())

    # Fallback: first h2 if no h1 exists at all
    if not hero_headline:
        h2 = soup.find("h2")
        if h2:
            hero_headline = clean_text(h2.get_text())

    # ── Hero subheadline ──────────────────────────────────────────────────────
    hero_subheadline = None

    if hero_container:
        for p in hero_container.find_all("p", limit=3):
            text = clean_text(p.get_text())
            if len(text) > 15:
                hero_subheadline = text
                break

    if not hero_subheadline:
        # First <p> that is a sibling or near descendant of the first heading
        first_heading = soup.find(["h1", "h2"])
        if first_heading:
            for sibling in first_heading.next_siblings:
                if getattr(sibling, "name", None) == "p":
                    text = clean_text(sibling.get_text())
                    if len(text) > 15:
                        hero_subheadline = text
                        break
            # Also try parent's <p> children
            if not hero_subheadline and first_heading.parent:
                for p in first_heading.parent.find_all("p", limit=3):
                    text = clean_text(p.get_text())
                    if len(text) > 15:
                        hero_subheadline = text
                        break

    # ── CTAs (primary + secondary) ────────────────────────────────────────────
    cta_candidates = soup.find_all(
        lambda t: (
            t.name in ("a", "button")
            and 2 < len(clean_text(t.get_text())) < 80
            and clean_text(t.get_text()).lower() not in CTA_EXCLUDE
        )
    )

    seen_texts: set[str] = set()
    primary_cta = None
    secondary_ctas: list[str] = []

    for tag in cta_candidates:
        text = clean_text(tag.get_text())
        text_lower = text.lower()
        if text_lower in seen_texts:
            continue
        seen_texts.add(text_lower)
        href = tag.get("href") if tag.name == "a" else None

        if primary_cta is None:
            primary_cta = {"text": text, "href": href}
        elif len(secondary_ctas) < 5:
            secondary_ctas.append(text)

    # ── Sections (max 6) ──────────────────────────────────────────────────────
    sections: list[dict] = []
    seen_headings: set[str] = set()

    # Walk candidate containers — section/article/div that carry headings
    for container in soup.find_all(["section", "article", "div"], limit=50):
        # Must have a direct-child heading (or at least one heading internally)
        heading_tag = container.find(["h2", "h3"], recursive=False) or \
                      container.find(["h2", "h3"])
        if not heading_tag:
            continue

        heading_text = clean_text(heading_tag.get_text())
        if not heading_text or len(heading_text) < 3:
            continue

        # Deduplicate
        if heading_text in seen_headings:
            continue
        seen_headings.add(heading_text)

        # Body summary: up to first 5 paragraphs → 2 sentences
        body_parts: list[str] = []
        for p in container.find_all("p", limit=5):
            t = clean_text(p.get_text())
            if len(t) > 20:
                body_parts.append(t)
        body_text = " ".join(body_parts)
        body_summary = first_two_sentences(body_text) if body_text else None

        sections.append({
            "id": css_selector(container),   # selector doubles as stable id
            "heading": heading_text,
            "body_summary": body_summary,
        })

        if len(sections) >= 6:
            break

    # ── Trust signals ─────────────────────────────────────────────────────────
    trust_signals: list[str] = []
    seen_trust: set[str] = set()

    # Class-based matches
    trust_els = soup.find_all(
        lambda t: t.name in ("div", "span", "section", "ul", "li", "p", "figure", "img")
        and any(k in " ".join(t.get("class", [])).lower() for k in TRUST_KEYWORDS)
    )
    for el in trust_els[:12]:
        if el.name == "img":
            text = clean_text(el.get("alt", ""))
        else:
            text = clean_text(el.get_text())
        if text and len(text) > 3 and text.lower() not in seen_trust:
            seen_trust.add(text.lower())
            trust_signals.append(text[:140])

    # Regex scan for rating/review patterns in full page text
    page_text = soup.get_text(separator=" ")
    for match in re.findall(
        r"[\d,]+(?:\.\d+)?\s*(?:\+\s*)?(?:stars?|reviews?|ratings?|customers?|users?|clients?)",
        page_text,
        re.I,
    )[:4]:
        cleaned = clean_text(match)
        if cleaned.lower() not in seen_trust:
            seen_trust.add(cleaned.lower())
            trust_signals.append(cleaned)

    # ── Existing color scheme ─────────────────────────────────────────────────
    color_hits: list[str] = []

    for style_tag in soup.find_all("style", limit=5):
        raw_css = style_tag.get_text()
        # Named CSS custom properties that sound like colors
        css_vars = re.findall(
            r"--[\w-]*(?:color|bg|background|primary|secondary|accent)[\w-]*\s*:\s*([#\w()%, ]+)",
            raw_css,
            re.I,
        )
        color_hits.extend(v.strip()[:20] for v in css_vars[:4])
        # Bare hex values
        hexes = re.findall(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", raw_css)
        color_hits.extend(f"#{h}" for h in hexes[:4])

    # Inline styles on root-level elements
    for el in soup.find_all(style=True, limit=15):
        inline = el.get("style", "")
        hexes = re.findall(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", inline)
        color_hits.extend(f"#{h}" for h in hexes[:2])

    # Deduplicate while preserving order
    seen_colors: set[str] = set()
    unique_colors: list[str] = []
    for c in color_hits:
        if c.lower() not in seen_colors:
            seen_colors.add(c.lower())
            unique_colors.append(c)

    if unique_colors:
        sample = ", ".join(unique_colors[:4])
        existing_color_scheme = f"Colors: {sample}"
    else:
        existing_color_scheme = "No inline color scheme detected"

    # ── Above-fold elements ───────────────────────────────────────────────────
    # Approximate: walk top-level body children; if too few, recurse one level.
    above_fold_elements: list[str] = []
    seen_tag_types: set[str] = set()
    body = soup.find("body")

    if body:
        for child in body.children:
            name = getattr(child, "name", None)
            if name and name in BLOCK_TYPES and name not in seen_tag_types:
                seen_tag_types.add(name)
                above_fold_elements.append(name)
            if len(above_fold_elements) >= 8:
                break

        # If body has a single wrapper div (SPA pattern), peek one level deeper
        if len(above_fold_elements) <= 2:
            for child in body.children:
                name = getattr(child, "name", None)
                if name in BLOCK_TYPES:
                    for grandchild in child.children:
                        gname = getattr(grandchild, "name", None)
                        if gname and gname in BLOCK_TYPES and gname not in seen_tag_types:
                            seen_tag_types.add(gname)
                            above_fold_elements.append(gname)
                        if len(above_fold_elements) >= 8:
                            break
                if len(above_fold_elements) >= 8:
                    break

    # ── Assemble output ───────────────────────────────────────────────────────
    return {
        # Compatibility / internal fields
        "url": url,
        "title": title,
        "meta_description": meta_description,
        # Spec fields
        "hero_headline": hero_headline,
        "hero_subheadline": hero_subheadline,
        "primary_cta": primary_cta,
        "secondary_ctas": secondary_ctas,
        "sections": sections,                    # max 6
        "trust_signals": trust_signals[:8],      # cap at 8
        "existing_color_scheme": existing_color_scheme,
        "above_fold_elements": above_fold_elements,
    }
