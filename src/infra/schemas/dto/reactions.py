import uuid

from pydantic import BaseModel

class AddReactionRequest(BaseModel):
    excerpt_id: uuid.UUID
    reaction: int

class DeleteReactionRequest(BaseModel):
    excerpt_id: uuid.UUID