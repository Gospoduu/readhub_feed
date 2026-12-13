import uuid
from datetime import datetime

from pydantic import BaseModel

class Excerpt(BaseModel):
    id: uuid.UUID
    book_id: uuid.UUID
    chapter_id: uuid.UUID
    text: str
    created_at: datetime