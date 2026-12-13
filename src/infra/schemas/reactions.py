import uuid
from datetime import datetime

from pydantic import BaseModel

class Reaction(BaseModel):
    excerpt_id: uuid.UUID
    user_id: uuid.UUID
    reaction: int
    created_at: datetime
