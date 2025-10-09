"""
Optimization service for feed formulation using linear programming.
"""
import pulp
from typing import Dict, List, Tuple, Any, Optional
from app.core.config import settings
from app.core.logging_config import logger


class OptimizationService:
    """Service class for feed formulation optimization."""
    
    def __init__(self):
        self.constraint_tracking = {
            "total_constraints": 0,
            "constraints_met": 0,
            "constraints_relaxed": 0,
            "constraints_failed": 0,
            "constraint_details": []
        }
    
    def optimize(
        self, 
        strategy: str,
        ingredients: List[str],
        costs: Dict[str, float],
        nutrients_list: List[Dict[str, Any]],
        ingredient_nutrients: Dict[str, Dict[str, float]],
        budget_limit: Optional[float] = None
    ) -> Tuple[Dict[str, float], Dict[str, Any]]:
        """
        Optimize feed formulation using the specified strategy.
        
        Args:
            strategy: Optimization strategy
            ingredients: List of ingredient names
            costs: Dictionary mapping ingredients to costs
            nutrients_list: List of nutrient requirements
            ingredient_nutrients: Dictionary mapping ingredients to nutrient compositions
            budget_limit: Budget limit for nutrient_max strategy
            
        Returns:
            Tuple of (ingredient_mix, optimization_result)
        """
        # Reset constraint tracking
        self.constraint_tracking = {
            "total_constraints": 0,
            "constraints_met": 0,
            "constraints_relaxed": 0,
            "constraints_failed": 0,
            "constraint_details": []
        }
        
        # Create optimization model
        model_name = f"FeedFormulation_{strategy.replace('_', '').title()}"
        model = pulp.LpProblem(model_name, pulp.LpMinimize)
        x = {i: pulp.LpVariable(i, lowBound=0) for i in ingredients}
        
        # Add base constraint: total must equal 1 (100%)
        model += pulp.lpSum([x[i] for i in ingredients]) == 1
        self.constraint_tracking["total_constraints"] += 1
        
        # Apply strategy-specific optimization
        if strategy == "least_cost":
            optimization_result = self._apply_least_cost_strategy(
                model, x, ingredients, costs, nutrients_list, ingredient_nutrients
            )
        elif strategy == "balanced":
            optimization_result = self._apply_balanced_strategy(
                model, x, ingredients, costs, nutrients_list, ingredient_nutrients
            )
        elif strategy == "nutrient_max":
            if budget_limit is None:
                raise ValueError("budget_limit is required for nutrient_max strategy")
            optimization_result = self._apply_nutrient_max_strategy(
                model, x, ingredients, costs, nutrients_list, ingredient_nutrients, budget_limit
            )
        else:
            raise ValueError(f"Invalid strategy: {strategy}")
        
        # Solve the model
        model.solve()
        
        # Check solution status
        if model.status != pulp.LpStatusOptimal:
            raise OptimizationError(
                status=model.status,
                strategy=strategy,
                constraint_tracking=self.constraint_tracking,
                nutrients_list=nutrients_list,
                ingredients=ingredients,
                ingredient_nutrients=ingredient_nutrients,
                budget_limit=budget_limit
            )
        
        # Extract solution
        mix = {}
        for i in ingredients:
            if x[i].varValue is not None:
                mix[i] = round(x[i].varValue, 4)
            else:
                raise OptimizationError(
                    status="NoSolution",
                    strategy=strategy,
                    constraint_tracking=self.constraint_tracking,
                    message=f"No solution found for ingredient: {i}"
                )
        
        return mix, optimization_result
    
    def _apply_least_cost_strategy(
        self, 
        model, 
        x, 
        ingredients, 
        costs, 
        nutrients_list, 
        ingredient_nutrients
    ) -> Dict[str, Any]:
        """Apply least cost strategy."""
        logger.info("Applying Least Cost – High Quality strategy")
        
        # Objective: minimize cost
        model += pulp.lpSum([costs[i] * x[i] for i in ingredients])
        
        # Add all nutrient constraints strictly
        for nutrient_req in nutrients_list:
            self._add_nutrient_constraint(
                model, x, nutrient_req, ingredients, ingredient_nutrients, strict=True
            )
        
        return {"strategy": "least_cost"}
    
    def _apply_balanced_strategy(
        self, 
        model, 
        x, 
        ingredients, 
        costs, 
        nutrients_list, 
        ingredient_nutrients
    ) -> Dict[str, Any]:
        """Apply balanced strategy."""
        logger.info("Applying Balanced Cost vs Nutrient Score strategy")
        
        # Weight factors
        cost_weight = settings.BALANCED_COST_WEIGHT
        nutrient_penalty_weight = settings.BALANCED_NUTRIENT_WEIGHT
        
        # Create deviation variables for nutrient constraints
        deviation_vars = {}
        nutrient_score = 0
        
        for nutrient_req in nutrients_list:
            nutrient_name = nutrient_req['nutrient']
            req_type = nutrient_req['type']
            req_value = nutrient_req['value']
            
            matching_nutrient_column = self._find_matching_nutrient_column(
                nutrient_name, ingredient_nutrients, ingredients
            )
            
            if matching_nutrient_column:
                nutrient_sum = pulp.lpSum([
                    ingredient_nutrients[ing].get(matching_nutrient_column, 0) * x[ing] 
                    for ing in ingredients
                ])
                
                # Create deviation variables
                pos_dev = pulp.LpVariable(f"pos_dev_{nutrient_name}", lowBound=0)
                neg_dev = pulp.LpVariable(f"neg_dev_{nutrient_name}", lowBound=0)
                deviation_vars[nutrient_name] = {"pos": pos_dev, "neg": neg_dev}
                
                self.constraint_tracking["total_constraints"] += 1
                
                if req_type == "min":
                    model += nutrient_sum + neg_dev >= req_value
                    model += nutrient_sum == req_value + pos_dev - neg_dev
                elif req_type == "max":
                    model += nutrient_sum <= req_value + pos_dev
                    model += nutrient_sum == req_value - neg_dev + pos_dev
                
                # Add to nutrient score (penalize deviations)
                nutrient_score += (pos_dev + neg_dev) * (1.0 / req_value if req_value > 0 else 1.0)
                
                self.constraint_tracking["constraint_details"].append({
                    "type": f"nutrient_{req_type}_balanced",
                    "nutrient": nutrient_name,
                    "value": req_value,
                    "status": "applied_with_deviation"
                })
        
        # Combined objective: minimize cost + nutrient deviation penalty
        model += pulp.lpSum([costs[i] * x[i] for i in ingredients]) * cost_weight + nutrient_score * nutrient_penalty_weight
        
        return {
            "strategy": "balanced",
            "nutrient_score": nutrient_score,
            "balance_ratio": cost_weight / nutrient_penalty_weight
        }
    
    def _apply_nutrient_max_strategy(
        self, 
        model, 
        x, 
        ingredients, 
        costs, 
        nutrients_list, 
        ingredient_nutrients,
        budget_limit
    ) -> Dict[str, Any]:
        """Apply nutrient maximization strategy."""
        logger.info(f"Applying Nutrient Maximization strategy with budget limit: {budget_limit}")
        
        # Budget constraint
        model += pulp.lpSum([costs[i] * x[i] for i in ingredients]) <= budget_limit
        self.constraint_tracking["total_constraints"] += 1
        self.constraint_tracking["constraint_details"].append({
            "type": "budget_limit",
            "value": budget_limit,
            "status": "applied"
        })
        
        # Maximize nutrient density (weighted sum of nutrients)
        nutrient_density = 0
        
        for nutrient_req in nutrients_list:
            nutrient_name = nutrient_req['nutrient']
            req_type = nutrient_req['type']
            req_value = nutrient_req['value']
            
            matching_nutrient_column = self._find_matching_nutrient_column(
                nutrient_name, ingredient_nutrients, ingredients
            )
            
            if matching_nutrient_column:
                nutrient_sum = pulp.lpSum([
                    ingredient_nutrients[ing].get(matching_nutrient_column, 0) * x[ing] 
                    for ing in ingredients
                ])
                
                # Add to nutrient density (weight by requirement value)
                weight = 1.0 / req_value if req_value > 0 else 1.0
                nutrient_density += nutrient_sum * weight
                
                # Add soft constraints (allow deviations but prefer meeting requirements)
                relaxation = settings.NUTRIENT_MAX_RELAXATION
                
                if req_type == "min":
                    relaxed_min = req_value * (1 - relaxation)
                    model += nutrient_sum >= relaxed_min
                    self.constraint_tracking["constraint_details"].append({
                        "type": "nutrient_minimum_relaxed",
                        "nutrient": nutrient_name,
                        "original_value": req_value,
                        "relaxed_value": relaxed_min,
                        "status": "relaxed"
                    })
                elif req_type == "max":
                    relaxed_max = req_value * (1 + relaxation)
                    model += nutrient_sum <= relaxed_max
                    self.constraint_tracking["constraint_details"].append({
                        "type": "nutrient_maximum_relaxed",
                        "nutrient": nutrient_name,
                        "original_value": req_value,
                        "relaxed_value": relaxed_max,
                        "status": "relaxed"
                    })
                
                self.constraint_tracking["total_constraints"] += 1
        
        # Objective: maximize nutrient density (minimize negative)
        model += -nutrient_density
        
        return {
            "strategy": "nutrient_max",
            "nutrient_density": nutrient_density
        }
    
    def _add_nutrient_constraint(
        self, 
        model, 
        x, 
        nutrient_req: Dict[str, Any], 
        ingredients: List[str], 
        ingredient_nutrients: Dict[str, Dict[str, float]],
        strict: bool = True
    ) -> None:
        """Add a nutrient constraint to the model."""
        nutrient_name = nutrient_req['nutrient']
        req_type = nutrient_req['type']
        req_value = nutrient_req['value']
        
        matching_nutrient_column = self._find_matching_nutrient_column(
            nutrient_name, ingredient_nutrients, ingredients
        )
        
        if matching_nutrient_column:
            nutrient_sum = pulp.lpSum([
                ingredient_nutrients[ing].get(matching_nutrient_column, 0) * x[ing] 
                for ing in ingredients
            ])
            
            self.constraint_tracking["total_constraints"] += 1
            
            if req_type == "min":
                model += nutrient_sum >= req_value
                constraint_type = "nutrient_minimum"
            elif req_type == "max":
                model += nutrient_sum <= req_value
                constraint_type = "nutrient_maximum"
            else:
                return
            
            self.constraint_tracking["constraint_details"].append({
                "type": constraint_type,
                "nutrient": nutrient_name,
                "value": req_value,
                "status": "applied"
            })
            
            logger.info(f"Applied {req_type} constraint for {nutrient_name}: {req_value}")
    
    def _find_matching_nutrient_column(
        self, 
        nutrient_name: str, 
        ingredient_nutrients: Dict[str, Dict[str, float]], 
        ingredients: List[str]
    ) -> Optional[str]:
        """Find matching nutrient column in ingredient data."""
        if not ingredients or not ingredient_nutrients.get(ingredients[0]):
            return None
            
        for col in ingredient_nutrients.get(ingredients[0], {}).keys():
            # Try to match nutrient names (case-insensitive, flexible matching)
            if (nutrient_name.lower() in col.lower() or 
                col.lower() in nutrient_name.lower() or
                any(keyword in col.lower() for keyword in nutrient_name.lower().split())):
                return col
        return None


class OptimizationError(Exception):
    """Custom exception for optimization errors."""
    
    def __init__(
        self, 
        status, 
        strategy: str,
        constraint_tracking: Dict[str, Any],
        nutrients_list: List[Dict[str, Any]],
        ingredients: List[str],
        ingredient_nutrients: Dict[str, Dict[str, float]],
        budget_limit: Optional[float] = None,
        message: Optional[str] = None
    ):
        self.status = status
        self.strategy = strategy
        self.constraint_tracking = constraint_tracking
        self.nutrients_list = nutrients_list
        self.ingredients = ingredients
        self.ingredient_nutrients = ingredient_nutrients
        self.budget_limit = budget_limit
        self.message = message or f"Optimization failed with strategy '{strategy}' and status: {status}"
        
        super().__init__(self.message)
