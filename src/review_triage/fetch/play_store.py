from datetime import UTC
from typing import Any

from google_play_scraper import Sort, reviews

from review_triage.models import Review, Store

PAGE_SIZE = 100


def parse_play_review(raw: dict[str, Any]) -> Review:
    """Map a google-play-scraper review to a `Review`, dropping user name and image."""
    return Review(
        id=raw["reviewId"],
        store=Store.PLAY,
        rating=raw["score"],
        text=raw["content"] or "",
        app_version=raw.get("appVersion") or raw.get("reviewCreatedVersion"),
        # The scraper returns naive datetimes in the machine's local timezone.
        created_at=raw["at"].astimezone(UTC),
        thumbs_up=raw.get("thumbsUpCount") or 0,
    )


def fetch_play_reviews(
    app_id: str, count: int = 500, lang: str = "en", country: str = "us"
) -> list[Review]:
    """Fetch up to `count` unique reviews, newest first. Returns fewer if the store runs out."""
    found: dict[str, Review] = {}
    token = None

    while len(found) < count:
        page, token = reviews(
            app_id,
            lang=lang,
            country=country,
            sort=Sort.NEWEST,
            count=PAGE_SIZE,
            continuation_token=token,
        )
        for raw in page:
            review = parse_play_review(raw)
            found.setdefault(review.id, review)
        if not page or token.token is None:
            break

    return list(found.values())[:count]
