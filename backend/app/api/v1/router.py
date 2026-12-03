"""
API v1 router — mounts all versioned route modules.
Milestone 0: no product routes yet.
"""

from fastapi import APIRouter

router = APIRouter()

# M1+: from app.api.v1 import products; router.include_router(products.router, ...)
