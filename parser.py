from __future__ import annotations

import argparse
from pathlib import Path
import re

import yaml


NEWSLETTERS_DIR = Path("newsletters")
OUTPUT_DIR = Path("relevant_papers")
CONFIG_PATH = Path("keywords.yaml")

ENTRY_RE = re.compile(
    r"""
    (?ms)
    ^\\+\s*
    (?:\(\*cross-listing\*\)\s*)?
    arXiv:(?P<arxiv_code>\S+).*?
    ^Title:\s*(?P<title>.*?)
    ^Authors:\s*(?P<authors>.*?)
    ^Categories:\s*(?P<categories>.*?)
    (?:^Comments:\s*.*?(?=^[A-Z][A-Za-z-]*:|^\\+))?
    ^\\+\s*
    (?P<abstract>.*?)
    ^\\+\s*\(
    """,
    re.VERBOSE,
)


def topic_matches(expr: str, text: str) -> bool:
    lowered_text = text.lower()
    normalized_expr, distance = normalize_topic_expression(expr)
    or_parts = [part.strip() for part in normalized_expr.split("||")]
    for part in or_parts:
        and_terms = [term.strip() for term in part.split("&&")]
        if distance is None:
            if all(re.search(rf"\b{re.escape(term)}\b", lowered_text, re.I) for term in and_terms):
                return True
            continue

        if terms_within_distance(and_terms, lowered_text, distance):
            return True
    return False


def normalize_topic_expression(expr: str | list) -> tuple[str, int | None]:
    if isinstance(expr, str):
        inline_match = re.search(r"&(\d+)&", expr)
        if inline_match:
            distance = int(inline_match.group(1))
            normalized_expr = re.sub(r"&\d+&", "&&", expr)
            return normalized_expr, distance
        return expr, None

    if isinstance(expr, list) and len(expr) == 2 and isinstance(expr[0], str) and isinstance(expr[1], int):
        return expr[0], expr[1]

    raise ValueError(
        "Topic expressions must be a string like 'a && b', "
        "'a &5& b', or a two-item list like ['a && b', 5]."
    )


def terms_within_distance(terms: list[str], text: str, distance: int) -> bool:
    if not terms:
        return False
    if len(terms) == 1:
        return re.search(rf"\b{re.escape(terms[0])}\b", text, re.I) is not None

    positions_by_term = [find_term_positions(term, text) for term in terms]
    if any(not positions for positions in positions_by_term):
        return False

    for anchor in positions_by_term[0]:
        if all(any(abs(anchor - candidate) <= distance for candidate in positions) for positions in positions_by_term[1:]):
            return True
    return False


def find_term_positions(term: str, text: str) -> list[int]:
    words = re.findall(r"\b\w+\b", text.lower())
    term_words = re.findall(r"\b\w+\b", term.lower())
    if not term_words:
        return []

    positions: list[int] = []
    span = len(term_words)
    for index in range(len(words) - span + 1):
        if words[index:index + span] == term_words:
            positions.append(index)
    return positions


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return slug or "unknown"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Parse downloaded newsletter files into per-paper markdown files."
    )
    parser.add_argument(
        "--date",
        help="Only parse one newsletter date in YYYY-MM-DD or YYYY_MM_DD format.",
    )
    return parser.parse_args()


def normalize_date_token(raw_value: str) -> str:
    normalized = raw_value.strip().replace("-", "_")
    if not re.fullmatch(r"\d{4}_\d{2}_\d{2}", normalized):
        raise ValueError(
            f"Unsupported date '{raw_value}'. Use YYYY-MM-DD or YYYY_MM_DD."
        )
    return normalized


def parse_newsletter(path: Path) -> list[dict[str, str]]:
    content = path.read_text(encoding="utf-8")
    entries = content.split("------------------------------------------------------------------------------")
    papers: list[dict[str, str]] = []

    for entry in entries:
        if "arXiv:" not in entry or "replaced with revised version" in entry:
            continue

        match = ENTRY_RE.search(entry)
        if not match:
            print(f"Failed to parse entry in {path}:")
            print(entry[:500])
            continue

        papers.append(
            {
                "arxiv_code": match.group("arxiv_code").strip(),
                "title": re.sub(r"\s+", " ", match.group("title")).strip(),
                "authors": re.sub(r"\s+", " ", match.group("authors")).strip(),
                "categories": re.sub(r"\s+", " ", match.group("categories")).strip(),
                "abstract": re.sub(r"\s+", " ", match.group("abstract")).strip(),
            }
        )

    return papers


def match_paper(paper: dict[str, str], keywords: dict) -> dict[str, list[str]]:
    full_text = f"{paper['title']} {paper['abstract']}"
    matched_topics = [
        topic
        for topic, expr in keywords.get("topic", {}).items()
        if topic_matches(expr, full_text)
    ]

    authors_list = [author.strip() for author in re.split(r",| and ", paper["authors"]) if author.strip()]
    matched_authors = [
        author for author in keywords.get("authors", []) if author in authors_list
    ]

    return {
        "topics": matched_topics,
        "authors": matched_authors,
    }


def build_markdown(paper: dict[str, str], newsletter_date: str, matches: dict[str, list[str]]) -> str:
    topic_line = ", ".join(matches["topics"]) or "None"
    author_line = ", ".join(matches["authors"]) or "None"
    return "\n".join(
        [
            f"# {paper['title']}",
            "",
            f"- arXiv: {paper['arxiv_code']}",
            f"- Newsletter date: {newsletter_date}",
            f"- Authors: {paper['authors']}",
            f"- Categories: {paper['categories']}",
            f"- Matched topics: {topic_line}",
            f"- Matched authors: {author_line}",
            f"- URL: https://arxiv.org/abs/{paper['arxiv_code']}",
            "",
            "## Abstract",
            "",
            paper["abstract"],
            "",
        ]
    )


def write_match_files(
    paper: dict[str, str],
    newsletter_date: str,
    matches: dict[str, list[str]],
) -> None:
    markdown = build_markdown(paper, newsletter_date, matches)

    for topic in matches["topics"]:
        output_path = OUTPUT_DIR / "by_topic" / slugify(topic) / newsletter_date / f"{paper['arxiv_code']}.md"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(markdown, encoding="utf-8")

    for author in matches["authors"]:
        output_path = OUTPUT_DIR / "by_authors" / slugify(author) / newsletter_date / f"{paper['arxiv_code']}.md"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(markdown, encoding="utf-8")


def main() -> None:
    args = parse_args()
    keywords = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    if args.date:
        newsletter_paths = [NEWSLETTERS_DIR / f"{normalize_date_token(args.date)}.txt"]
    else:
        newsletter_paths = sorted(NEWSLETTERS_DIR.glob("*.txt"))
    (OUTPUT_DIR / "by_topic").mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "by_authors").mkdir(parents=True, exist_ok=True)

    total_papers = 0
    total_matches = 0

    for newsletter_path in newsletter_paths:
        if not newsletter_path.exists():
            print(f"Skipping missing newsletter: {newsletter_path}")
            continue
        newsletter_date = newsletter_path.stem
        papers = parse_newsletter(newsletter_path)
        total_papers += len(papers)

        for paper in papers:
            matches = match_paper(paper, keywords)
            if not matches["topics"] and not matches["authors"]:
                continue

            write_match_files(paper, newsletter_date, matches)
            total_matches += 1

    print(
        f"Processed {len(newsletter_paths)} newsletters, "
        f"{total_papers} papers, {total_matches} matched papers."
    )


if __name__ == "__main__":
    main()
