import argparse
import html
from pathlib import Path
import re


SOURCE_DIR = Path("relevant_papers")
OUTPUT_DIR = Path("summary")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a markdown summary for one newsletter date."
    )
    parser.add_argument(
        "date",
        help="Newsletter date in YYYY-MM-DD or YYYY_MM_DD format.",
    )
    return parser.parse_args()


def normalize_date_token(raw_value: str) -> str:
    normalized = raw_value.strip().replace("-", "_")
    if not re.fullmatch(r"\d{4}_\d{2}_\d{2}", normalized):
        raise ValueError(
            f"Unsupported date '{raw_value}'. Use YYYY-MM-DD or YYYY_MM_DD."
        )
    return normalized


def read_paper_markdown(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    title = lines[0].removeprefix("# ").strip() if lines else path.stem
    metadata: dict[str, str] = {"title": title}
    for line in lines[1:]:
        if not line.startswith("- "):
            continue
        key, _, value = line[2:].partition(":")
        metadata[key.strip().lower().replace(" ", "_")] = value.strip()

    abstract_match = re.search(r"## Abstract\s+(.*)", text, re.DOTALL)
    metadata["abstract"] = abstract_match.group(1).strip() if abstract_match else ""
    metadata["path"] = str(path)
    return metadata


def collect_grouped_papers(base_dir: Path, date_token: str) -> dict[str, list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = {}
    if not base_dir.exists():
        return grouped

    for group_dir in sorted(path for path in base_dir.iterdir() if path.is_dir()):
        date_dir = group_dir / date_token
        if not date_dir.exists():
            continue
        grouped[group_dir.name] = [
            read_paper_markdown(path)
            for path in sorted(date_dir.glob("*.md"))
        ]
    return grouped


def render_section(title: str, grouped: dict[str, list[dict[str, str]]]) -> list[str]:
    lines = [f"## {title}", ""]
    if not grouped:
        lines.extend(["No papers found.", ""])
        return lines

    for group_name, papers in grouped.items():
        lines.append(f"### {group_name}")
        lines.append("")
        for paper in papers:
            lines.extend(
                [
                    f"#### {paper['title']}",
                    "",
                    f"- arXiv: {paper.get('arxiv', '')}",
                    f"- Authors: {paper.get('authors', '')}",
                    f"- Categories: {paper.get('categories', '')}",
                    f"- URL: {paper.get('url', '')}",
                    "",
                    paper.get("abstract", ""),
                    "",
                ]
            )
    return lines


def slug_label(name: str) -> str:
    return name.replace("_", " ")


def render_paper_card(paper: dict[str, str]) -> str:
    title = html.escape(paper["title"])
    arxiv_id = html.escape(paper.get("arxiv", ""))
    authors = html.escape(paper.get("authors", ""))
    categories = html.escape(paper.get("categories", ""))
    abstract = html.escape(paper.get("abstract", ""))
    url = paper.get("url", "")

    link_html = ""
    if url:
        safe_url = html.escape(url, quote=True)
        link_html = f'<a class="paper-link" href="{safe_url}">Open on arXiv</a>'

    return f"""
<article class="paper-card">
  <div class="paper-top">
    <div class="paper-id">{arxiv_id}</div>
    {link_html}
  </div>
  <h4>{title}</h4>
  <div class="meta-row"><span class="meta-label">Authors</span><span>{authors}</span></div>
  <div class="meta-row"><span class="meta-label">Categories</span><span>{categories}</span></div>
  <p class="abstract">{abstract}</p>
</article>
""".strip()


def render_group_block(group_name: str, papers: list[dict[str, str]]) -> str:
    paper_cards = "\n".join(render_paper_card(paper) for paper in papers)
    return f"""
<section class="group-block">
  <div class="group-header">
    <span class="group-badge">{html.escape(slug_label(group_name))}</span>
    <span class="group-count">{len(papers)} paper{'s' if len(papers) != 1 else ''}</span>
  </div>
  <div class="paper-grid">
    {paper_cards}
  </div>
</section>
""".strip()


def render_html_section(title: str, grouped: dict[str, list[dict[str, str]]]) -> str:
    if not grouped:
        return f"""
<section class="section-block">
  <div class="section-heading">
    <h2>{html.escape(title)}</h2>
  </div>
  <div class="empty-state">No papers found.</div>
</section>
""".strip()

    blocks = "\n".join(
        render_group_block(group_name, papers)
        for group_name, papers in grouped.items()
    )
    return f"""
<section class="section-block">
  <div class="section-heading">
    <h2>{html.escape(title)}</h2>
  </div>
  {blocks}
</section>
""".strip()


def build_html_summary(
    date_token: str,
    by_topic: dict[str, list[dict[str, str]]],
    by_authors: dict[str, list[dict[str, str]]],
) -> str:
    topic_count = sum(len(papers) for papers in by_topic.values())
    author_count = sum(len(papers) for papers in by_authors.values())
    styles = """
body {
  margin: 0;
  background: #f3f0e8;
  color: #1f2937;
  font-family: Georgia, "Times New Roman", serif;
}
.page {
  max-width: 980px;
  margin: 0 auto;
  padding: 28px 20px 48px;
}
.hero {
  background: linear-gradient(135deg, #17324d 0%, #285b63 45%, #d7b66f 100%);
  color: #fffdf6;
  border-radius: 24px;
  padding: 28px 30px;
  box-shadow: 0 18px 48px rgba(23, 50, 77, 0.18);
}
.eyebrow {
  text-transform: uppercase;
  letter-spacing: 0.12em;
  font-size: 12px;
  opacity: 0.82;
}
.hero h1 {
  margin: 10px 0 8px;
  font-size: 36px;
  line-height: 1.1;
}
.hero p {
  margin: 0;
  max-width: 720px;
  font-size: 16px;
  line-height: 1.55;
}
.stats {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 22px;
}
.stat {
  background: rgba(255, 253, 246, 0.16);
  border: 1px solid rgba(255, 253, 246, 0.22);
  border-radius: 999px;
  padding: 8px 14px;
  font-size: 14px;
}
.section-block {
  margin-top: 30px;
}
.section-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}
.section-heading h2 {
  margin: 0;
  font-size: 24px;
  color: #102a43;
}
.group-block {
  background: #fffdf9;
  border: 1px solid #eadfcb;
  border-radius: 20px;
  padding: 18px;
  margin-bottom: 18px;
  box-shadow: 0 10px 28px rgba(48, 63, 80, 0.06);
}
.group-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.group-badge {
  display: inline-block;
  background: #102a43;
  color: #fffdf9;
  border-radius: 999px;
  padding: 7px 12px;
  font-size: 13px;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.group-count {
  color: #5b6574;
  font-size: 14px;
}
.paper-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 14px;
}
.paper-card {
  background: #ffffff;
  border: 1px solid #ece6d8;
  border-radius: 16px;
  padding: 16px;
}
.paper-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}
.paper-id {
  font-family: "Courier New", monospace;
  font-size: 13px;
  color: #7c5d1f;
  background: #f8f1df;
  border-radius: 999px;
  padding: 5px 10px;
}
.paper-link {
  color: #0b6e4f;
  text-decoration: none;
  font-size: 14px;
  font-weight: 600;
}
.paper-card h4 {
  margin: 0 0 12px;
  color: #172b4d;
  font-size: 22px;
  line-height: 1.25;
}
.meta-row {
  display: grid;
  grid-template-columns: 92px 1fr;
  gap: 10px;
  margin-bottom: 8px;
  font-size: 14px;
  line-height: 1.45;
}
.meta-label {
  color: #6b7280;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-size: 11px;
}
.abstract {
  margin: 14px 0 0;
  color: #334155;
  font-size: 15px;
  line-height: 1.6;
}
.empty-state {
  background: #fffdf9;
  border: 1px dashed #d7c8ab;
  border-radius: 16px;
  padding: 20px;
  color: #6b7280;
}
@media (max-width: 700px) {
  .page {
    padding: 16px 12px 32px;
  }
  .hero {
    padding: 22px 18px;
  }
  .hero h1 {
    font-size: 28px;
  }
  .paper-card h4 {
    font-size: 19px;
  }
  .meta-row {
    grid-template-columns: 1fr;
    gap: 4px;
  }
}
"""

    return "\n".join(
        [
            "<!DOCTYPE html>",
            "<html>",
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<style>",
            styles,
            "</style>",
            "</head>",
            "<body>",
            '<div class="page">',
            '<header class="hero">',
            '<div class="eyebrow">arXiv newsletter digest</div>',
            f"<h1>Summary for {html.escape(date_token)}</h1>",
            "<p>Curated matches from the configured keyword and author filters, organized for quick morning reading.</p>",
            '<div class="stats">',
            f'<div class="stat">{topic_count} topic matches</div>',
            f'<div class="stat">{author_count} author matches</div>',
            f'<div class="stat">Generated from summary/{html.escape(date_token)}.md</div>',
            "</div>",
            "</header>",
            render_html_section("By Topic", by_topic),
            render_html_section("By Authors", by_authors),
            "</div>",
            "</body>",
            "</html>",
        ]
    )


def main() -> None:
    args = parse_args()
    date_token = normalize_date_token(args.date)

    by_topic = collect_grouped_papers(SOURCE_DIR / "by_topic", date_token)
    by_authors = collect_grouped_papers(SOURCE_DIR / "by_authors", date_token)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / f"{date_token}.md"
    html_output_path = OUTPUT_DIR / f"{date_token}.html"

    lines = [
        f"# Summary for {date_token}",
        "",
        *render_section("By Topic", by_topic),
        *render_section("By Authors", by_authors),
    ]

    markdown_text = "\n".join(lines)
    output_path.write_text(markdown_text, encoding="utf-8")
    html_output_path.write_text(
        build_html_summary(date_token, by_topic, by_authors),
        encoding="utf-8",
    )
    print(f"Saved summary to {output_path}")
    print(f"Saved HTML summary to {html_output_path}")


if __name__ == "__main__":
    main()
