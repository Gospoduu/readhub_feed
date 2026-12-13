from fastapi import APIRouter

from .excerpts import router as excerpts_router
from .reactions import router as reactions_router

router = APIRouter(prefix="/v1")
router.include_router(excerpts_router)
router.include_router(reactions_router)