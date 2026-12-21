from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class Store(StrEnum):
    PLAY = "play"
    APP_STORE = "app_store"


class Review(BaseModel):
    id: str
    store: Store
    rating: int = Field(ge=1, le=5)
    title: str | None = None
    text: str
    app_version: str | None = None
    created_at: datetime
    thumbs_up: int = 0
