"""API v1 router — mounts all versioned route modules."""

from fastapi import APIRouter

from app.api.v1 import products

router = APIRouter()
router.include_router(products.router, prefix="/products", tags=["products"])
