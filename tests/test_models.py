from datetime import datetime

import pytest
from pydantic import ValidationError

from review_triage.models import Review, Store


def test_rejects_bad_rating():
    with pytest.raises(ValidationError):
        Review(id="1", store=Store.PLAY, rating=6, text="x", created_at=datetime.now())
