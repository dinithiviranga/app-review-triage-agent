from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from review_triage.fetch import play_store
from review_triage.models import Store


def raw_review(review_id="r1", **overrides):
    data = {
        "reviewId": review_id,
        "userName": "Someone",
        "userImage": "https://example.com/a.png",
        "content": "Backup stopped working",
        "score": 2,
        "thumbsUpCount": 3,
        "reviewCreatedVersion": "4.0.0",
        "at": datetime(2026, 12, 20, 9, 0),
        "appVersion": "4.0.0",
    }
    return data | overrides


@pytest.fixture
def fake_store(monkeypatch):
    """Serve the given pages in order, recording the token passed to each call."""

    def install(pages):
        tokens = []

        def fake_reviews(app_id, *, continuation_token=None, **kwargs):
            tokens.append(continuation_token.token if continuation_token else None)
            index = len(tokens) - 1
            following = index + 1 if index + 1 < len(pages) else None
            return pages[index], SimpleNamespace(token=following)

        monkeypatch.setattr(play_store, "reviews", fake_reviews)
        return tokens

    return install


def test_maps_fields():
    review = play_store.parse_play_review(raw_review())

    assert review.id == "r1"
    assert review.store == Store.PLAY
    assert review.rating == 2
    assert review.text == "Backup stopped working"
    assert review.app_version == "4.0.0"
    assert review.thumbs_up == 3
    assert review.created_at.tzinfo == UTC
    assert review.created_at == datetime(2026, 12, 20, 9, 0).astimezone()


def test_handles_missing_text_and_version():
    raw = raw_review(content=None, appVersion=None, reviewCreatedVersion=None)
    review = play_store.parse_play_review(raw)

    assert review.text == ""
    assert review.app_version is None


def test_follows_continuation_token_until_store_runs_out(fake_store):
    tokens = fake_store([[raw_review("a")], [raw_review("b")]])

    result = play_store.fetch_play_reviews("app", count=10)

    assert [r.id for r in result] == ["a", "b"]
    assert tokens == [None, 1]


def test_stops_at_count(fake_store):
    tokens = fake_store([[raw_review("a"), raw_review("b")], [raw_review("c")]])

    result = play_store.fetch_play_reviews("app", count=1)

    assert [r.id for r in result] == ["a"]
    assert tokens == [None]


def test_removes_duplicates_across_pages(fake_store):
    fake_store([[raw_review("a")], [raw_review("a"), raw_review("b")]])

    result = play_store.fetch_play_reviews("app", count=10)

    assert [r.id for r in result] == ["a", "b"]
