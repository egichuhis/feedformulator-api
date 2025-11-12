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
        # temporary storage for model objects needed to compute post-solve metrics
        self._last_deviation_vars = {}
        self._last_balance_ratio = None
    
    def optimize(
        self, 
        strategy: str,
        ingredients: List[str],
        costs: Dict[str, float],
        nutrients_list: List[Dict[str, Any]],
        ingredient_nutrients: Dict[str, Dict[str, float]],
        ingredient_meta: Optional[Dict[str, Dict[str, float]]] = None,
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
        
        # Reset any per-run temp state
        self._last_deviation_vars = {}
        self._last_balance_ratio = None

        # Create optimization model
        model_name = f"FeedFormulation_{strategy.replace('_', '').title()}"
        model = pulp.LpProblem(model_name, pulp.LpMinimize)
        x = {i: pulp.LpVariable(i, lowBound=0) for i in ingredients}
        
        # Add base constraint: total must equal 1 (100%)
        model += pulp.lpSum([x[i] for i in ingredients]) == 1
        self.constraint_tracking["total_constraints"] += 1

        # Apply per-ingredient max inclusion constraints if provided (as fraction 0-1)
        try:
            if ingredient_meta:
                max_inc_map = ingredient_meta.get('max_inclusion', {}) or {}
                avail_map = ingredient_meta.get('available_qty', {}) or {}
                for ing in ingredients:
                    if ing not in x:
                        continue
                    mv = None
                    if ing in max_inc_map:
                        try:
                            mv = float(max_inc_map.get(ing))
                            if mv > 1:
                                mv = mv / 100.0
                        except Exception:
                            mv = None

                    # If available quantity is provided and less than 1.0, interpret as max fraction per kg
                    av = None
                    if ing in avail_map:
                        try:
                            av = float(avail_map.get(ing))
                        except Exception:
                            av = None
                    # If av is meaningful and < 1, use it to tighten mv
                    applied_mv = mv
                    if av is not None and av < 1.0:
                        # av is a fraction of 1 kg (e.g., 0.05 means 50g available)
                        if applied_mv is None:
                            applied_mv = av
                        else:
                            applied_mv = min(applied_mv, av)

                    if applied_mv is not None:
                        model += x[ing] <= applied_mv
                        self.constraint_tracking['total_constraints'] += 1
                        self.constraint_tracking['constraint_details'].append({
                            'type': 'max_inclusion',
                            'nutrient': None,
                            'ingredient': ing,
                            'value': applied_mv,
                            'direction': 'max',
                            'status': 'applied',
                            'note': ('applied via available_qty' if (av is not None and av < 1.0) else 'applied via max_inclusion')
                        })
        except Exception:
            pass
        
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
        
        # Solve the model using the default CBC solver but capture execution errors
        try:
            # Prefer an explicit command to make solver invocation deterministic
            solver = pulp.PULP_CBC_CMD(msg=0)
            result = model.solve(solver)
        except Exception as solver_exc:
            # Surface solver execution errors as OptimizationError so the API can
            # return a structured response instead of a 500 internal error.
            raise OptimizationError(
                status="SolverExecutionError",
                strategy=strategy,
                constraint_tracking=self.constraint_tracking,
                nutrients_list=nutrients_list,
                ingredients=ingredients,
                ingredient_nutrients=ingredient_nutrients,
                budget_limit=budget_limit,
                message=f"Solver execution failed: {str(solver_exc)}"
            )

        # Determine readable status
        try:
            status_str = pulp.LpStatus[model.status]
        except Exception:
            status_str = str(model.status)

        # Check solution status
        if status_str != 'Optimal':
            # Provide the solver status string in the OptimizationError
            raise OptimizationError(
                status=status_str,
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

        # Log ingredient values to help debug narrow selection
        try:
            for ing in ingredients:
                val = x[ing].varValue
                logger.info(f"Ingredient '{ing}' inclusion: {val}")
        except Exception:
            pass

        # Evaluate which constraints are met by the returned mix for reporting and compute nutrient score
        nutrient_score = None
        try:
            nutrient_score = self._evaluate_constraints(mix, nutrients_list, ingredient_nutrients)
        except Exception:
            # Non-fatal: if evaluation fails leave tracking as-is
            nutrient_score = None

        # Build numeric optimization_result for API consumption
        if isinstance(optimization_result, dict):
            # ensure we don't leak pulp objects
            if strategy == 'balanced':
                optimization_result['nutrient_score'] = round(nutrient_score, 2) if nutrient_score is not None else 0.0
                optimization_result['balance_ratio'] = self._last_balance_ratio or optimization_result.get('balance_ratio', 0.0)
            elif strategy == 'nutrient_max':
                # compute a simple nutrient_density metric from mix if possible
                try:
                    density = 0.0
                    for nutrient_req in nutrients_list:
                        matching = self._find_matching_nutrient_column(nutrient_req['nutrient'], ingredient_nutrients, ingredients)
                        if matching:
                            # weighted sum
                            weight = 1.0 / nutrient_req['value'] if nutrient_req['value'] > 0 else 1.0
                            total = sum(ingredient_nutrients.get(ing, {}).get(matching, 0.0) * mix.get(ing, 0.0) for ing in ingredients)
                            density += total * weight
                    optimization_result['nutrient_density'] = round(density, 4)
                except Exception:
                    optimization_result['nutrient_density'] = optimization_result.get('nutrient_density', 0.0)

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
        
        # Create deviation variables for nutrient constraints (unique, sanitized names)
        deviation_vars = {}
        nutrient_score = 0

        for idx, nutrient_req in enumerate(nutrients_list):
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

                # Sanitize nutrient name for variable names and ensure uniqueness with index
                safe_name = ''.join(ch if ch.isalnum() else '_' for ch in nutrient_name)
                pos_name = f"pos_dev_{safe_name}_{idx}"
                neg_name = f"neg_dev_{safe_name}_{idx}"

                # Create deviation variables
                pos_dev = pulp.LpVariable(pos_name, lowBound=0)
                neg_dev = pulp.LpVariable(neg_name, lowBound=0)
                deviation_vars[nutrient_name] = {"pos": pos_dev, "neg": neg_dev}
                # store names for post-solve retrieval
                self._last_deviation_vars[nutrient_name] = (pos_dev, neg_dev)

                self.constraint_tracking["total_constraints"] += 1

                # For balanced strategy, express nutrient_sum relative to requirement allowing deviations
                if req_type == "min":
                    # nutrient_sum = req_value + pos_dev - neg_dev; pos_dev penalizes exceeding, neg_dev penalizes shortfall
                    model += nutrient_sum == req_value + pos_dev - neg_dev
                elif req_type == "max":
                    # nutrient_sum = req_value - neg_dev + pos_dev; pos_dev penalizes exceedance, neg_dev helps model symmetry
                    model += nutrient_sum == req_value - neg_dev + pos_dev

                # Penalize deviation variables in nutrient_score (normalized)
                nutrient_score += (pos_dev + neg_dev) * (1.0 / req_value if req_value > 0 else 1.0)

                self.constraint_tracking["constraint_details"].append({
                    "type": f"nutrient_{req_type}_balanced",
                    "nutrient": nutrient_name,
                    "value": req_value,
                    "direction": 'min' if req_type == 'min' else 'max',
                    "status": "applied_with_deviation"
                })
        
        # Combined objective: minimize cost + nutrient deviation penalty
        model += pulp.lpSum([costs[i] * x[i] for i in ingredients]) * cost_weight + nutrient_score * nutrient_penalty_weight
        self._last_balance_ratio = cost_weight / nutrient_penalty_weight
        return {
            "strategy": "balanced",
            "nutrient_score": 0.0,
            "balance_ratio": self._last_balance_ratio
        }

    def _evaluate_constraints(self, mix: Dict[str, float], nutrients_list: List[Dict[str, Any]], ingredient_nutrients: Dict[str, Dict[str, float]]):
        """Evaluate which constraints are met by the provided mix and update constraint_tracking."""
        # Compute actual nutrient totals for mix
        actuals = {}
        for ing, frac in mix.items():
            for nut, val in ingredient_nutrients.get(ing, {}).items():
                actuals[nut] = actuals.get(nut, 0.0) + val * frac

        met = 0
        failed = 0
        relaxed = 0

        # Evaluate each tracked constraint detail if it corresponds to nutrient min/max
        for detail in self.constraint_tracking.get('constraint_details', []):
            nut = detail.get('nutrient')
            if not nut:
                continue
            req_type = 'min' if 'minimum' in detail.get('type', '') else ('max' if 'maximum' in detail.get('type', '') else None)
            expected = detail.get('value')
            # Find matching actual by flexible key
            actual_val = None
            # Try exact first
            if nut in actuals:
                actual_val = actuals[nut]
            else:
                # try substring match
                for k in actuals.keys():
                    if nut.lower() in k.lower() or k.lower() in nut.lower():
                        actual_val = actuals[k]
                        break

            if actual_val is None:
                # Can't evaluate
                detail['status'] = 'unknown'
                continue

            # Apply tolerance
            tol = 1e-6
            if req_type == 'min':
                if actual_val + tol >= expected:
                    detail['status'] = 'met'
                    met += 1
                else:
                    detail['status'] = 'failed'
                    failed += 1
            elif req_type == 'max':
                if actual_val - tol <= expected:
                    detail['status'] = 'met'
                    met += 1
                else:
                    detail['status'] = 'failed'
                    failed += 1

        # Update tracking
        self.constraint_tracking['constraints_met'] = met
        self.constraint_tracking['constraints_failed'] = failed
        self.constraint_tracking['constraints_relaxed'] = relaxed

        # Ensure constraint_details entries have normalized keys for expected fields
        for d in self.constraint_tracking.get('constraint_details', []):
            d.setdefault('status', 'applied')
            # Normalize value field
            if 'value' not in d and 'relaxed_value' in d:
                d['value'] = d.get('relaxed_value')
            if 'direction' not in d:
                # infer direction from type if possible
                t = d.get('type', '')
                if 'min' in t:
                    d['direction'] = 'min'
                elif 'max' in t:
                    d['direction'] = 'max'
                else:
                    d['direction'] = None

        # Compute a simple nutrient score (0-100) based on met vs failed constraints
        total_scored = met + failed
        if total_scored == 0:
            score = 0.0
        else:
            score = (met / float(total_scored)) * 100.0
        return round(score, 2)
    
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
                        "direction": 'min',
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
                        "direction": 'max',
                        "status": "relaxed"
                    })
                
                self.constraint_tracking["total_constraints"] += 1
        
        # Objective: maximize nutrient density (minimize negative)
        model += -nutrient_density
        
        # nutrient_density is a pulp expression during model building; return numeric placeholder
        return {
            "strategy": "nutrient_max",
            "nutrient_density": 0.0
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
            # Build the linear expression for this nutrient
            nutrient_sum = pulp.lpSum([
                ingredient_nutrients[ing].get(matching_nutrient_column, 0) * x[ing]
                for ing in ingredients
            ])

            # Heuristic: detect unit/scale mismatches between requirement values and ingredient nutrient magnitudes
            try:
                max_val = max((ingredient_nutrients[ing].get(matching_nutrient_column, 0) for ing in ingredients), default=0)
            except Exception:
                max_val = 0

            applied_value = req_value
            scaling_applied = None
            if max_val and req_value > max_val * 10:
                # Try scaling down by powers of 10 to bring requirement into comparable range
                for factor in [10, 100, 1000, 10000]:
                    scaled = req_value / factor
                    if scaled <= max_val * 10:
                        applied_value = scaled
                        scaling_applied = factor
                        break

            self.constraint_tracking["total_constraints"] += 1

            if req_type == "min":
                model += nutrient_sum >= applied_value
                constraint_type = "nutrient_minimum"
            elif req_type == "max":
                model += nutrient_sum <= applied_value
                constraint_type = "nutrient_maximum"
            else:
                return

            detail = {
                "type": constraint_type,
                "nutrient": nutrient_name,
                "value": applied_value,
                "original_value": req_value,
                "status": "applied"
            }
            if scaling_applied:
                detail["scaling_applied"] = scaling_applied
                detail["note"] = f"Requirement scaled down by {scaling_applied} to match ingredient magnitudes"

            self.constraint_tracking["constraint_details"].append(detail)

            logger.info(f"Applied {req_type} constraint for {nutrient_name}: {applied_value} (original: {req_value})")
    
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
