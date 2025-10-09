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
    budget_limit: Optional[float] = Query(default=None, description="Budget limit for nutrient_max strategy")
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
        ingredients_list, costs = IngredientsParser.parse_ingredients(ingredients.file)
        nutrients_list = RequirementsParser.parse_requirements(requirements.file)
        nutrient_matrix_df, nutrient_columns = NutrientMatrixParser.parse_nutrient_matrix(nutrient_matrix.file)
        
        # Merge nutrient data
        ingredient_nutrients = NutrientMatrixParser.merge_nutrient_data(ingredients_list, nutrient_matrix_df)
        
        # Perform optimization
        mix, optimization_result = optimization_service.optimize(
            strategy=strategy,
            ingredients=ingredients_list,
            costs=costs,
            nutrients_list=nutrients_list,
            ingredient_nutrients=ingredient_nutrients,
            budget_limit=budget_limit
        )
        
        # Calculate total cost
        total_cost = round(sum(costs[i] * mix[i] for i in ingredients_list), 2)
        
        # Build response
        response_data = {
            "status": pulp.LpStatus[pulp.LpStatusOptimal],
            "strategy": strategy,
            "mix": mix,
            "cost_per_kg": total_cost,
            "ingredients_used": len([i for i in ingredients_list if mix.get(i, 0) > 0]),
            "total_ingredients": len(ingredients_list),
            "constraint_summary": optimization_service.constraint_tracking,
            "message": _generate_success_message(strategy, total_cost, optimization_service.constraint_tracking)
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
                "budget_utilization": (total_cost / budget_limit) * 100
            })
        
        # Add nutrient analysis
        response_data["nutrient_analysis"] = _calculate_nutrient_analysis(mix, ingredient_nutrients)
        
        logger.info(f"Optimization completed successfully for {len(ingredients_list)} ingredients")
        return JSONResponse(response_data)

    except OptimizationError as e:
        error_detail = _generate_optimization_error_response(e)
        logger.error(f"Optimization failed with strategy '{strategy}': {e.status}")
        raise HTTPException(status_code=400, detail=error_detail)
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
