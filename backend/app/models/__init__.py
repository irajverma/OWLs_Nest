"""SQLAlchemy ORM model registry for OWL's Nest."""

from app.models.allergen import ProductAllergen
from app.models.ingredient import ProductIngredient
from app.models.nutrition import ProductNutrition
from app.models.nutrition_observation import ProductNutritionObservation
from app.models.product import Product
from app.models.provenance_log import DataProvenanceLog
from app.models.scoring_result import ScoringResultRecord
from app.models.source_record import ProductSourceRecord

__all__ = [
    "DataProvenanceLog",
    "Product",
    "ProductAllergen",
    "ProductIngredient",
    "ProductNutrition",
    "ProductNutritionObservation",
    "ProductSourceRecord",
    "ScoringResultRecord",
]
