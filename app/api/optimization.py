"""
Optimization API endpoints.
"""
from fastapi import APIRouter, UploadFile, File, HTTPException, Query
from fastapi.responses import JSONResponse
from typing import Optional
import pulp

from app.models.schemas import OptimizationResponse, ErrorDetail
from app.services.optimization_service import OptimizationService, OptimizationError
from app.utils.file_parser import (
    ExcelFileParser, IngredientsParser, RequirementsParser, NutrientMatrixParser
)
from app.core.config import settings
from app.core.logging_config import logger

router = APIRouter(prefix="/api/v1", tags=["optimization"])

# Initialize optimization service
optimization_service = OptimizationService()


@router.post("/optimize", response_model=OptimizationResponse)
async def optimize_feed(
    ingredients: UploadFile = File(...), 
    requirements: UploadFile = File(...),
    nutrient_matrix: UploadFile = File(...),
    strategy: str = Query(default="least_cost", description="Optimization strategy"),
    budget_limit: Optional[float] = Query(default=None, description="Budget limit for nutrient_max strategy"),
    allow_fallback: bool = Query(default=False, description="If true, allow fallback strategies when the requested strategy fails")
):
    """
    Optimize feed formulation using multiple strategies.
    
    **Strategies:**
    - `least_cost`: Minimize cost while meeting all nutrient constraints strictly
    - `balanced`: Balance cost minimization with nutrient requirement satisfaction
    - `nutrient_max`: Maximize nutrient coverage within a fixed cost budget
    
    **Parameters:**
    - `strategy`: Choose from least_cost, balanced, or nutrient_max
    - `budget_limit`: Required for nutrient_max strategy (cost ceiling)
    """
    try:
        # Validate strategy parameter
        if strategy not in settings.VALID_STRATEGIES:
            raise HTTPException(
                status_code=400, 
                detail=f"Invalid strategy '{strategy}'. Must be one of: {', '.join(settings.VALID_STRATEGIES)}"
            )
        # Validate budget_limit for nutrient_max strategy
        if strategy == "nutrient_max" and budget_limit is None:
            raise HTTPException(
                status_code=400,
                detail="budget_limit is required for 'nutrient_max' strategy"
            )
        
        # Validate file types
        ExcelFileParser.validate_file_type(ingredients.filename)
        ExcelFileParser.validate_file_type(requirements.filename)
        ExcelFileParser.validate_file_type(nutrient_matrix.filename)
        
        logger.info(f"Processing files with strategy '{strategy}': {ingredients.filename}, {requirements.filename}, {nutrient_matrix.filename}" + 
                   (f" (Budget limit: {budget_limit})" if budget_limit else ""))
        
        # Parse files
        ingredients_list, costs, ingredient_meta = IngredientsParser.parse_ingredients(ingredients.file)
        nutrients_list = RequirementsParser.parse_requirements(requirements.file)
        nutrient_matrix_df, nutrient_columns = NutrientMatrixParser.parse_nutrient_matrix(nutrient_matrix.file)
        
        # Merge nutrient data
        ingredient_nutrients = NutrientMatrixParser.merge_nutrient_data(ingredients_list, nutrient_matrix_df)

        # Basic validation: ensure we have requirements and some nutrient mapping
        logger.info(f"Parsed {len(nutrients_list)} nutrient requirements and nutrient matrix with {len(ingredient_nutrients)} ingredient entries")
        if not nutrients_list:
            raise HTTPException(status_code=400, detail="No nutrient requirements found in requirements file")

        matched_count = len([ing for ing in ingredients_list if any(v != 0.0 for v in ingredient_nutrients.get(ing, {}).values())])
        logger.info(f"Ingredients with nutrient data: {matched_count}/{len(ingredients_list)}")
        if matched_count == 0:
            raise HTTPException(status_code=400, detail="No ingredients in NutrientMatrix matched the Ingredients file; check naming and headers")
        
        # Perform optimization with fallback logic
        try:
            mix, optimization_result = optimization_service.optimize(
                strategy=strategy,
                ingredients=ingredients_list,
                costs=costs,
                nutrients_list=nutrients_list,
                ingredient_nutrients=ingredient_nutrients,
                ingredient_meta=ingredient_meta,
                budget_limit=budget_limit
            )
        except OptimizationError as oe:
            # If fallback not allowed, re-raise so caller sees the error
            if not allow_fallback:
                logger.error(f"Strategy '{strategy}' failed and fallback not allowed: {oe.message}")
                raise

            # If fallback allowed, try fallbacks in order
            if strategy == 'least_cost':
                logger.warning("Least cost failed, attempting 'balanced' fallback")
                try:
                    mix, optimization_result = optimization_service.optimize(
                        strategy='balanced',
                        ingredients=ingredients_list,
                        costs=costs,
                        nutrients_list=nutrients_list,
                        ingredient_nutrients=ingredient_nutrients,
                        budget_limit=budget_limit
                    )
                    strategy = 'balanced'
                except OptimizationError as oe2:
                    # Try nutrient_max if budget provided
                    if budget_limit is not None:
                        logger.warning("Balanced failed, attempting 'nutrient_max' fallback")
                        mix, optimization_result = optimization_service.optimize(
                            strategy='nutrient_max',
                            ingredients=ingredients_list,
                            costs=costs,
                            nutrients_list=nutrients_list,
                            ingredient_nutrients=ingredient_nutrients,
                            budget_limit=budget_limit
                        )
                        strategy = 'nutrient_max'
                    else:
                        # re-raise original
                        raise
            else:
                # re-raise for other strategies
                raise
        
        # Calculate total cost (mix is in fraction of 1.0)
        total_cost = round(sum(costs.get(i, 0.0) * mix.get(i, 0.0) for i in ingredients_list), 2)

        # Convert mix fractions to percentage inclusion rates (0-100)
        mix_percent = {k: round(v * 100, 2) for k, v in mix.items()}

        # Build a constraint summary mapping statuses to counts for clearer dashboard use
        cs = optimization_service.constraint_tracking.copy()
        # Normalize constraint details status values (ensure keys exist)
        for d in cs.get('constraint_details', []):
            d.setdefault('status', 'applied')

        # Compute budget utilization if budget provided
        utilization = None
        if budget_limit and budget_limit > 0:
            try:
                utilization = round((total_cost / budget_limit) * 100, 2)
            except Exception:
                utilization = None

        response_data = {
            "status": "success",
            "strategy": strategy,
            "mix": mix_percent,
            "cost_per_kg": total_cost,
            "budget_utilization": utilization,
            "ingredients_used": len([i for i in ingredients_list if mix.get(i, 0) > 1e-9]),
            "total_ingredients": len(ingredients_list),
            "constraint_summary": cs,
            "message": _generate_success_message(strategy, total_cost, cs)
        }

        # Add strategy-specific fields
        if strategy == "balanced":
            response_data.update({
                "nutrient_score": optimization_result.get("nutrient_score", 0),
                "balance_ratio": optimization_result.get("balance_ratio", 0)
            })
        elif strategy == "nutrient_max":
            response_data.update({
                "nutrient_density": optimization_result.get("nutrient_density", 0),
                "budget_utilization": utilization
            })

        # Add nutrient analysis (actual nutrient amounts in final mix)
        response_data["nutrient_analysis"] = _calculate_nutrient_analysis(mix, ingredient_nutrients)

        logger.info(f"Optimization completed successfully for {len(ingredients_list)} ingredients")
        return JSONResponse(_sanitize_for_json(response_data))

    except OptimizationError as e:
        # Return structured JSON with helpful fields for dashboard debugging
        error_detail = _generate_optimization_error_response(e)
        logger.error(f"Optimization failed with strategy '{strategy}': {e.status} - {e.message}")
        # Return HTTP 400 with JSON detail (sanitized)
        return JSONResponse(status_code=400, content=_sanitize_for_json({"status": "failure", "error": error_detail}))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in optimize_feed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/optimize-relaxed")
async def optimize_feed_relaxed(
    ingredients: UploadFile = File(...), 
    requirements: UploadFile = File(...),
    nutrient_matrix: UploadFile = File(...),
    relax_percentage: float = Query(default=0.1, description="Constraint relaxation percentage")
):
    """
    Optimize feed formulation with relaxed constraints to handle infeasible solutions.
    This endpoint relaxes nutrient constraints by the specified percentage to find a feasible solution.
    """
    try:
        # Validate file types
        ExcelFileParser.validate_file_type(ingredients.filename)
        ExcelFileParser.validate_file_type(requirements.filename)
        ExcelFileParser.validate_file_type(nutrient_matrix.filename)
        
        if relax_percentage < 0 or relax_percentage > 1:
            raise HTTPException(
                status_code=400, 
                detail="Relax percentage must be between 0 and 1"
            )
        
        logger.info(f"Processing files with {relax_percentage*100}% constraint relaxation")
        
        # Use the same parsing logic as the main optimize function
        # For now, return a placeholder response
        return JSONResponse({
            "message": f"Relaxed optimization with {relax_percentage*100}% constraint relaxation",
            "note": "This endpoint is designed to handle infeasible solutions by relaxing constraints",
            "status": "placeholder - full implementation needed"
        })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in optimize_feed_relaxed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


def _generate_success_message(strategy: str, total_cost: float, constraint_tracking: dict) -> str:
    """Generate success message based on strategy."""
    if strategy == "least_cost":
        message = f"Least Cost optimization completed. Cost: {total_cost} per kg"
        if constraint_tracking["constraints_met"] > 0:
            message += f" with {constraint_tracking['constraints_met']} nutrient constraints met."
    elif strategy == "balanced":
        message = f"Balanced optimization completed. Cost: {total_cost} per kg"
    elif strategy == "nutrient_max":
        message = f"Nutrient maximization completed within budget. Cost: {total_cost} per kg"
    else:
        message = f"Optimization completed. Cost: {total_cost} per kg"
    
    return message


def _calculate_nutrient_analysis(mix: dict, ingredient_nutrients: dict) -> dict:
    """Calculate actual nutrient values in the final mix."""
    nutrient_analysis = {}
    
    for ingredient, ratio in mix.items():
        if ratio > 0 and ingredient in ingredient_nutrients:
            for nutrient_name, nutrient_value in ingredient_nutrients[ingredient].items():
                if nutrient_name not in nutrient_analysis:
                    nutrient_analysis[nutrient_name] = 0
                nutrient_analysis[nutrient_name] += nutrient_value * ratio
    
    # Round nutrient analysis values
    return {k: round(v, 4) for k, v in nutrient_analysis.items()}


def _generate_optimization_error_response(error: OptimizationError) -> dict:
    """Generate detailed error response for optimization failures."""
    error_detail = {
        "status": str(error.status),
        "strategy": error.strategy,
        "message": error.message
    }
    
    if str(error.status) == "Infeasible":
        error_detail["possible_causes"] = [
            "Constraints are too restrictive - no solution exists that satisfies all requirements",
            "Nutrient requirements may be conflicting or impossible to achieve with available ingredients",
            "Minimum nutrient levels may be set too high for the available ingredient composition",
            "Maximum nutrient levels may be set too low for the available ingredient composition",
            "Budget limit may be too low for nutrient requirements" if error.strategy == "nutrient_max" else "Ingredient costs may be preventing a feasible solution"
        ]
        
        strategy_suggestions = {
            "least_cost": [
                "Try the 'balanced' strategy to allow small nutrient deviations",
                "Review and relax some nutrient constraints",
                "Check if minimum nutrient levels are achievable"
            ],
            "balanced": [
                "Try the 'nutrient_max' strategy with a higher budget limit",
                "Adjust the balance between cost and nutrient requirements",
                "Review nutrient constraint values"
            ],
            "nutrient_max": [
                "Increase the budget limit",
                "Try the 'balanced' strategy instead",
                "Review nutrient requirements for feasibility"
            ]
        }
        
        error_detail["suggestions"] = strategy_suggestions.get(error.strategy, [
            "Review nutrient requirements - some may be too strict",
            "Check if minimum nutrient levels are achievable with available ingredients",
            "Consider relaxing some maximum nutrient constraints",
            "Verify ingredient nutrient composition data is accurate"
        ])
        
        # Strategy-specific helpful message
        if error.strategy == "least_cost":
            error_detail["helpful_message"] = "No feasible solution found with current constraints. Consider relaxing limits or reviewing nutrient matrix."
        elif error.strategy == "balanced":
            error_detail["helpful_message"] = "Balanced optimization failed. Try adjusting the balance between cost and nutrient requirements."
        elif error.strategy == "nutrient_max":
            error_detail["helpful_message"] = f"Nutrient maximization failed within budget of {error.budget_limit}. Try increasing the budget or relaxing nutrient requirements."
        
        # Enhanced debugging information
        error_detail["debug_info"] = {
            "total_ingredients": len(error.ingredients),
            "nutrient_constraints_applied": error.constraint_tracking["total_constraints"],
            "nutrient_requirements_found": len(error.nutrients_list) if error.nutrients_list else 0,
            "ingredients_with_nutrient_data": len([ing for ing in error.ingredients if error.ingredient_nutrients.get(ing, {})]),
            "constraint_tracking": error.constraint_tracking,
            "budget_limit": error.budget_limit if error.strategy == "nutrient_max" else None
        }
    
    return error_detail


def _sanitize_for_json(obj):
    """Recursively sanitize an object so it's JSON serializable.

    Converts pulp objects and other non-serializable types to strings or numbers.
    """
    # Primitive types
    if obj is None or isinstance(obj, (str, bool, int, float)):
        return obj

    # pulp LpVariable or expressions -> convert to name/string
    try:
        import pulp as _pulp
        if isinstance(obj, _pulp.LpVariable):
            return str(obj.name)
        # affine expressions, constraints, etc.
        if hasattr(_pulp, 'LpAffineExpression') and isinstance(obj, _pulp.LpAffineExpression):
            return str(obj)
        if hasattr(_pulp, 'LpConstraint') and isinstance(obj, _pulp.LpConstraint):
            return str(obj)
    except Exception:
        pass

    # dict -> sanitize keys and values (ensure keys are strings)
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            # keys must be str/int/float/bool/None for JSON - coerce to str if needed
            if not isinstance(k, (str, int, float, bool)):
                k = str(k)
            out[str(k)] = _sanitize_for_json(v)
        return out

    # list/tuple/set -> convert to list
    if isinstance(obj, (list, tuple, set)):
        return [_sanitize_for_json(v) for v in obj]

    # Pydantic models or objects with dict()
    if hasattr(obj, 'dict'):
        try:
            return _sanitize_for_json(obj.dict())
        except Exception:
            pass

    # Fallback: convert to string
    try:
        return str(obj)
    except Exception:
        return None
