"""
Strategy metadata endpoint.
"""
from fastapi import APIRouter
from typing import List, Dict, Any
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.logging_config import logger

router = APIRouter(prefix="/api/v1", tags=["strategies"])


class StrategyParam(BaseModel):
    name: str
    in_: str = Field(alias="in")
    required: bool
    type: str
    description: str
    example: Any = None


class StrategyInfo(BaseModel):
    id: str
    name: str
    description: str
    parameters: List[StrategyParam]
    examples: List[str] = []
    notes: str | None = None

    class Config:
        schema_extra = {
            "example": {
                "id": "least_cost",
                "name": "Least Cost (High Quality)",
                "description": "Minimize cost while meeting all nutrient constraints strictly.",
                "parameters": [
                    {"name": "strategy", "in": "query", "required": True, "type": "string", "description": "Optimization strategy", "example": "least_cost"}
                ],
                "examples": ["curl -X POST '/api/v1/optimize?strategy=least_cost' -F ingredients=@Ingredients.xlsx -F requirements=@Requirements.xlsx -F nutrient_matrix=@NutrientMatrix.xlsx"],
                "notes": "Will fail if constraints are infeasible. API attempts 'balanced' fallback automatically."
            }
        }


def _build_strategy_info() -> List[Dict]:
    """Build metadata for available strategies using settings."""
    mapping = {
        "least_cost": {
            "name": "Least Cost (High Quality)",
            "description": "Minimize cost while meeting all nutrient constraints strictly.",
            "examples": ["curl -X POST '/api/v1/optimize?strategy=least_cost' -F ingredients=@Ingredients.xlsx -F requirements=@Requirements.xlsx -F nutrient_matrix=@NutrientMatrix.xlsx"],
            "notes": "Will fail if constraints are infeasible. API attempts 'balanced' fallback automatically."
        },
        "balanced": {
            "name": "Balanced Cost vs Nutrient Score",
            "description": "Balance cost minimization with small deviations from nutrient targets.",
            "examples": ["curl -X POST '/api/v1/optimize?strategy=balanced' -F ingredients=@Ingredients.xlsx -F requirements=@Requirements.xlsx -F nutrient_matrix=@NutrientMatrix.xlsx"],
            "notes": f"Uses weights: cost={settings.BALANCED_COST_WEIGHT}, nutrient_penalty={settings.BALANCED_NUTRIENT_WEIGHT}."
        },
        "nutrient_max": {
            "name": "Maximize Nutrient Density within Budget",
            "description": "Maximize overall nutrient density subject to a cost budget.",
            "examples": ["curl -X POST '/api/v1/optimize?strategy=nutrient_max&budget_limit=30.0' -F ingredients=@Ingredients.xlsx -F requirements=@Requirements.xlsx -F nutrient_matrix=@NutrientMatrix.xlsx"],
            "notes": f"Default relaxation: {settings.NUTRIENT_MAX_RELAXATION*100}% of requirement values."
        }
    }

    result = []
    for s in settings.VALID_STRATEGIES:
        info = mapping.get(s, {})
        params = [
            {"name": "strategy", "in": "query", "required": True, "type": "string", "description": "Optimization strategy", "example": s}
        ]
        if s == 'nutrient_max':
            params.append({"name": "budget_limit", "in": "query", "required": True, "type": "number", "description": "Budget limit per kg (currency)"})

        result.append({
            "id": s,
            "name": info.get('name', s),
            "description": info.get('description', ''),
            "parameters": params,
            "examples": info.get('examples', []),
            "notes": info.get('notes')
        })

    return result


@router.get("/strategies", response_model=List[StrategyInfo])
def list_strategies():
    logger.info("Listing available optimization strategies")
    return _build_strategy_info()
