import argparse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

MAX_RESULTS = 5000


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download arXiv papers for a target submission date."
    )
    parser.add_argument(
        "--date",
        dest="target_date",
        help="Target submission date in YYYY-MM-DD or YYYY_MM_DD format. You can also use 'today' or 'yesterday'. Defaults to yesterday in UTC.",
    )
    parser.add_argument(
        "--categories",
        nargs="+",
        default=["cs.AI", "cs.CV"],
        help="arXiv categories to include. Matches primary submissions and cross-listings. Defaults to cs.AI cs.CV.",
    )
    return parser.parse_args()


def resolve_target_date(raw_value: str | None) -> date:
    today_utc = datetime.now(timezone.utc).date()

    if raw_value is None or raw_value.lower() == "yesterday":
        return today_utc - timedelta(days=1)
    if raw_value.lower() == "today":
        return today_utc

    for fmt in ("%Y-%m-%d", "%Y_%m_%d"):
        try:
            return datetime.strptime(raw_value, fmt).date()
        except ValueError:
            continue

    raise ValueError(
        f"Unsupported date '{raw_value}'. Use YYYY-MM-DD, YYYY_MM_DD, today, or yesterday."
    )


def newsletter_window(target_date: date) -> tuple[datetime, datetime]:
    end = datetime.combine(target_date - timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    end = end.replace(hour=18)
    start = end - timedelta(days=1)
    return start, end


def build_query(start: datetime, end: datetime) -> str:
    # Query a slightly wider window, then apply an exact half-open filter locally.
    # This keeps us aligned with the cs newsletter batch:
    # [target_date - 2 days 18:00 UTC, target_date - 1 day 18:00 UTC).
    start_token = start.strftime("%Y%m%d%H%M")
    end_token = end.strftime("%Y%m%d%H%M")
    return f"submittedDate:[{start_token} TO {end_token}]"


def main() -> None:
    args = parse_args()
    target_date = resolve_target_date(args.target_date)
    categories = args.categories
    start_dt, end_dt = newsletter_window(target_date)
    try:
        import arxiv
    except ModuleNotFoundError as exc:
        raise SystemExit(
            "Missing dependency: install the 'arxiv' package first, for example with `pip install arxiv`."
        ) from exc

    query = build_query(start_dt, end_dt)

    search = arxiv.Search(
        query=query,
        max_results=MAX_RESULTS,
        sort_by=arxiv.SortCriterion.SubmittedDate,
        sort_order=arxiv.SortOrder.Ascending,
    )

    client = arxiv.Client()
    entries = []
    included_categories = set(categories)
    seen_ids = set()

    for paper in client.results(search):
        published_dt = paper.published.astimezone(timezone.utc)
        if not (start_dt <= published_dt < end_dt):
            continue

        paper_categories = set(paper.categories)
        if not (paper_categories & included_categories):
            continue

        short_id = paper.get_short_id()
        if short_id in seen_ids:
            continue
        seen_ids.add(short_id)

        paper_categories = set(paper.categories)
        is_cross_listing = (
            getattr(paper, "primary_category", None) not in included_categories
            and bool(paper_categories & included_categories)
        )
        cross_listing_label = " (*cross-listing*)" if is_cross_listing else ""
        entries.append(
            f"""\\
arXiv:{paper.get_short_id()}{cross_listing_label}
Date: {paper.published.strftime('%a, %d %b %Y %H:%M:%S GMT')}

Title: {paper.title}
Authors: {", ".join(a.name for a in paper.authors)}
Categories: {", ".join(paper.categories)}
\\
{paper.summary}
\\ ({paper.entry_id})
"""
        )

    newsletter = "\n------------------------------------------------------------------------------\n".join(entries)

    Path("newsletters").mkdir(exist_ok=True)

    filename = target_date.strftime("%Y_%m_%d")
    output_path = Path("newsletters") / f"{filename}.txt"
    output_path.write_text(newsletter, encoding="utf-8")

    print(
        f"Saved {len(entries)} papers for newsletter date {target_date.isoformat()} "
        f"covering {start_dt.strftime('%Y-%m-%d %H:%M UTC')} to "
        f"{end_dt.strftime('%Y-%m-%d %H:%M UTC')} "
        f"from {', '.join(categories)} to {output_path}"
    )


if __name__ == "__main__":
    main()
