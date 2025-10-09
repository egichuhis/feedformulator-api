"""
Pydantic models for API request/response schemas.
"""
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field


class OptimizationRequest(BaseModel):
    """Request schema for optimization endpoints."""
    strategy: str = Field(default="least_cost", description="Optimization strategy")
    budget_limit: Optional[float] = Field(default=None, description="Budget limit for nutrient_max strategy")
    relax_percentage: Optional[float] = Field(default=0.1, description="Constraint relaxation percentage")


class ConstraintDetail(BaseModel):
    """Individual constraint detail."""
    type: str = Field(description="Type of constraint")
    nutrient: Optional[str] = Field(default=None, description="Nutrient name if applicable")
    value: float = Field(description="Constraint value")
    original_value: Optional[float] = Field(default=None, description="Original value before relaxation")
    relaxed_value: Optional[float] = Field(default=None, description="Relaxed value")
    status: str = Field(description="Constraint status")


class ConstraintSummary(BaseModel):
    """Summary of constraint tracking."""
    total_constraints: int = Field(description="Total number of constraints")
    constraints_met: int = Field(description="Number of constraints met")
    constraints_relaxed: int = Field(description="Number of constraints relaxed")
    constraints_failed: int = Field(description="Number of constraints failed")
    constraint_details: List[ConstraintDetail] = Field(description="Detailed constraint information")


class OptimizationResponse(BaseModel):
    """Response schema for optimization results."""
    status: str = Field(description="Optimization status")
    strategy: str = Field(description="Strategy used")
    mix: Dict[str, float] = Field(description="Ingredient mix ratios")
    cost_per_kg: float = Field(description="Cost per kilogram")
    ingredients_used: int = Field(description="Number of ingredients used")
    total_ingredients: int = Field(description="Total number of ingredients available")
    constraint_summary: ConstraintSummary = Field(description="Constraint tracking summary")
    message: str = Field(description="Human-readable result message")
    
    # Optional fields based on strategy
    nutrient_score: Optional[float] = Field(default=None, description="Nutrient score for balanced strategy")
    balance_ratio: Optional[float] = Field(default=None, description="Balance ratio for balanced strategy")
    nutrient_density: Optional[float] = Field(default=None, description="Nutrient density for nutrient_max strategy")
    budget_utilization: Optional[float] = Field(default=None, description="Budget utilization percentage")
    nutrient_analysis: Optional[Dict[str, float]] = Field(default=None, description="Actual nutrient values in final mix")
    nutrient_requirements_found: Optional[int] = Field(default=None, description="Number of nutrient requirements found")


class ErrorDetail(BaseModel):
    """Error response schema."""
    status: str = Field(description="Error status")
    strategy: Optional[str] = Field(default=None, description="Strategy that failed")
    message: str = Field(description="Error message")
    possible_causes: Optional[List[str]] = Field(default=None, description="Possible causes of the error")
    suggestions: Optional[List[str]] = Field(default=None, description="Suggestions to fix the error")
    helpful_message: Optional[str] = Field(default=None, description="Strategy-specific helpful message")
    debug_info: Optional[Dict[str, Any]] = Field(default=None, description="Debug information")


class HealthResponse(BaseModel):
    """Health check response schema."""
    status: str = Field(description="Service status")
    service: Optional[str] = Field(default=None, description="Service name")


class RootResponse(BaseModel):
    """Root endpoint response schema."""
    message: str = Field(description="Welcome message")
    status: str = Field(description="Service status")


class IngredientData(BaseModel):
    """Individual ingredient data."""
    name: str = Field(description="Ingredient name")
    cost: float = Field(description="Ingredient cost")
    nutrients: Dict[str, float] = Field(description="Nutrient composition")


class NutrientRequirement(BaseModel):
    """Individual nutrient requirement."""
    nutrient: str = Field(description="Nutrient name")
    type: str = Field(description="Requirement type (min/max)")
    value: float = Field(description="Requirement value")


class DebugResponse(BaseModel):
    """Debug endpoint response schema."""
    ingredients_summary: Dict[str, Any] = Field(description="Ingredients file summary")
    requirements_summary: Dict[str, Any] = Field(description="Requirements file summary")
    nutrient_matrix_summary: Dict[str, Any] = Field(description="Nutrient matrix file summary")
    parsing_status: str = Field(description="Overall parsing status")
    recommendations: Optional[List[str]] = Field(default=None, description="Parsing recommendations")


class ConstraintAnalysisResponse(BaseModel):
    """Constraint analysis response schema."""
    ingredients_analysis: Dict[str, Any] = Field(description="Ingredients analysis")
    nutrient_analysis: Dict[str, Any] = Field(description="Nutrient analysis")
    requirements_analysis: Dict[str, Any] = Field(description="Requirements analysis")
    potential_issues: List[str] = Field(description="Potential issues found")
    recommendations: List[str] = Field(description="Recommendations to fix issues")
