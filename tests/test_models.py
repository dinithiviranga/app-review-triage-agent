from datetime import datetime

import pytest
from pydantic import ValidationError

from review_triage.models import Review, Store


def make_review(**overrides):
    data = {
        "id": "1",
        "store": Store.PLAY,
        "rating": 4,
        "text": "Great app",
        "created_at": datetime(2026, 12, 1),
    }
    data.update(overrides)
    return Review(**data)


def test_valid_review():
    review = make_review()
    assert review.store == Store.PLAY
    assert review.rating == 4
    assert review.title is None


def test_rejects_text_rating():
    with pytest.raises(ValidationError):
        make_review(rating="five")


def test_rejects_rating_above_five():
    with pytest.raises(ValidationError):
        make_review(rating=6)
