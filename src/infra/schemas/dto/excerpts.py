# src/infra/schemas/dto/excerpts.py

from uuid import UUID

from pydantic import BaseModel, Field


class CreateExcerptRequest(BaseModel):
    book_id: UUID
    chapter_id: UUID
    text: str = Field(min_length=1, max_length=2000)