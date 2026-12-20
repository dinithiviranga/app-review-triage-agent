import pytest
from pydantic import ValidationError


def test_rejects_bad_rating():
    with pytest.raises(ValidationError):
        Review(id="1", store=Store.PLAY, rating=6, text="x", created_at=datetime.now())
