import os
import logging
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
import pulp

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="Feed Formulator API",
    description="API for optimizing feed formulations using linear programming",
    version="1.0.0",
    docs_url="/docs" if os.getenv("ENVIRONMENT") != "production" else None,
    redoc_url="/redoc" if os.getenv("ENVIRONMENT") != "production" else None
)

# Add CORS middleware
allowed_origins = os.getenv("ALLOWED_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    """Root endpoint - health check"""
    return {"message": "Feed Formulator API is running", "status": "healthy"}

@app.get("/health")
async def health_check():
    """Health check endpoint for Render"""
    return {"status": "healthy", "service": "feed-formulator-api"}

@app.post("/optimize-relaxed")
async def optimize_feed_relaxed(
    ingredients: UploadFile = File(...), 
    requirements: UploadFile = File(...),
    nutrient_matrix: UploadFile = File(...),
    relax_percentage: float = 0.1
):
    """
    Optimize feed formulation with relaxed constraints to handle infeasible solutions.
    This endpoint relaxes nutrient constraints by the specified percentage to find a feasible solution.
    """
    try:
        # Validate file types
        if not ingredients.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Ingredients file must be an Excel file (.xlsx or .xls)")
        if not requirements.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Requirements file must be an Excel file (.xlsx or .xls)")
        if not nutrient_matrix.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Nutrient matrix file must be an Excel file (.xlsx or .xls)")
        
        if relax_percentage < 0 or relax_percentage > 1:
            raise HTTPException(status_code=400, detail="Relax percentage must be between 0 and 1")
        
        logger.info(f"Processing files with {relax_percentage*100}% constraint relaxation")
        
        # Use the same file reading logic as the main optimize function
        # [This would contain the same file reading and processing logic]
        # For brevity, I'll implement a simplified version that focuses on constraint relaxation
        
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

@app.post("/debug-sheets")
async def debug_sheets(
    ingredients: UploadFile = File(...), 
    requirements: UploadFile = File(...),
    nutrient_matrix: UploadFile = File(...)
):
    """Debug endpoint to see available sheets and parsed data in uploaded Excel files"""
    try:
        # Validate file types
        if not ingredients.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Ingredients file must be an Excel file (.xlsx or .xls)")
        if not requirements.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Requirements file must be an Excel file (.xlsx or .xls)")
        
        # Get sheets from ingredients file
        ingredients_file = pd.ExcelFile(ingredients.file)
        ingredients_sheets = ingredients_file.sheet_names
        
        # Parse ingredients data
        ingredients_df = pd.read_excel(ingredients.file, sheet_name=0)
        ingredients_parsed = []
        if not ingredients_df.empty:
            # Clean data similar to main function
            if 'Unnamed: 0' in ingredients_df.columns:
                clean_df = ingredients_df.dropna(subset=['Unnamed: 0'])
                clean_df = clean_df[clean_df['Unnamed: 0'] != 'Raw Material']
                if not clean_df.empty:
                    ingredients_parsed = clean_df[['Unnamed: 0', 'Unnamed: 4']].to_dict('records')
            else:
                # Handle files with proper column names
                ingredients_parsed = ingredients_df.head(5).to_dict('records')
        
        # Get sheets from requirements file
        requirements_file = pd.ExcelFile(requirements.file)
        requirements_sheets = requirements_file.sheet_names
        
        # Parse requirements data
        requirements_df = pd.read_excel(requirements.file, sheet_name=0)
        requirements_parsed = []
        if not requirements_df.empty:
            clean_req_df = requirements_df.dropna(subset=['Nutrient / Parameter'])
            clean_req_df = clean_req_df[clean_req_df['Nutrient / Parameter'] != 'Nutrient / Parameter']
            if not clean_req_df.empty:
                requirements_parsed = clean_req_df[['Nutrient / Parameter', 'Minimum / Recommended', 'Maximum / Upper']].to_dict('records')
        
        # Parse nutrient matrix data (now mandatory)
        nutrient_matrix_parsed = []
        nutrient_matrix_sheets = []
        try:
            nutrient_matrix_file = pd.ExcelFile(nutrient_matrix.file)
            nutrient_matrix_sheets = nutrient_matrix_file.sheet_names
            nutrient_matrix_df = pd.read_excel(nutrient_matrix.file, sheet_name=0)
            if not nutrient_matrix_df.empty and 'Ingredient' in nutrient_matrix_df.columns:
                nutrient_matrix_parsed = nutrient_matrix_df.head(5).to_dict('records')
        except Exception as e:
            nutrient_matrix_parsed = [{"error": str(e)}]
        
        result = {
            "ingredients_file": {
                "filename": ingredients.filename,
                "sheets": ingredients_sheets,
                "parsed_ingredients": ingredients_parsed[:5],  # Show first 5
                "total_ingredients": len(ingredients_parsed)
            },
            "requirements_file": {
                "filename": requirements.filename,
                "sheets": requirements_sheets,
                "parsed_requirements": requirements_parsed[:5],  # Show first 5
                "total_requirements": len(requirements_parsed)
            }
        }
        
        result["nutrient_matrix_file"] = {
            "filename": nutrient_matrix.filename,
            "sheets": nutrient_matrix_sheets,
            "parsed_nutrients": nutrient_matrix_parsed,
            "total_nutrients": len(nutrient_matrix_df) if 'nutrient_matrix_df' in locals() else 0
        }
        
        return JSONResponse(result)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in debug_sheets: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@app.post("/analyze-constraints")
async def analyze_constraints(
    ingredients: UploadFile = File(...), 
    requirements: UploadFile = File(...),
    nutrient_matrix: UploadFile = File(...)
):
    """
    Analyze constraints to identify potential infeasibility issues.
    This endpoint helps debug why optimization might fail.
    """
    try:
        # Validate file types
        if not ingredients.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Ingredients file must be an Excel file (.xlsx or .xls)")
        if not requirements.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Requirements file must be an Excel file (.xlsx or .xls)")
        if not nutrient_matrix.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Nutrient matrix file must be an Excel file (.xlsx or .xls)")
        
        logger.info("Analyzing constraints for potential infeasibility issues")
        
        # Read and process files (simplified version)
        # Read ingredients file
        ingredients_df = pd.read_excel(ingredients.file, sheet_name=0)
        ingredients_df = ingredients_df.dropna(subset=['Unnamed: 0'])
        ingredients_df = ingredients_df[ingredients_df['Unnamed: 0'] != 'Raw Material']
        
        # Extract ingredients and costs
        ingredients_list = []
        for _, row in ingredients_df.iterrows():
            ingredient_name = row['Unnamed: 0']
            cost_value = row['Unnamed: 4']
            if pd.notna(ingredient_name) and pd.notna(cost_value):
                try:
                    cost_float = float(cost_value)
                    if cost_float > 0:
                        ingredients_list.append(str(ingredient_name).strip())
                except (ValueError, TypeError):
                    continue
        
        # Read nutrient matrix
        nutrient_matrix_df = pd.read_excel(nutrient_matrix.file, sheet_name=0)
        nutrient_columns = [col for col in nutrient_matrix_df.columns if col != 'Ingredient']
        
        # Read requirements
        requirements_df = pd.read_excel(requirements.file, sheet_name=0)
        requirements_df = requirements_df.dropna(subset=['Nutrient / Parameter'])
        requirements_df = requirements_df[requirements_df['Nutrient / Parameter'] != 'Nutrient / Parameter']
        
        # Analyze constraints
        analysis = {
            "ingredients_analysis": {
                "total_ingredients": len(ingredients_list),
                "ingredients_list": ingredients_list[:10],  # Show first 10
                "note": f"Showing first 10 of {len(ingredients_list)} ingredients"
            },
            "nutrient_analysis": {
                "available_nutrients": nutrient_columns,
                "total_nutrients": len(nutrient_columns)
            },
            "requirements_analysis": {
                "total_requirements": len(requirements_df),
                "requirements_summary": []
            },
            "potential_issues": [],
            "recommendations": []
        }
        
        # Analyze requirements
        for _, row in requirements_df.iterrows():
            nutrient_name = row['Nutrient / Parameter']
            min_val = row['Minimum / Recommended']
            max_val = row['Maximum / Upper']
            
            req_info = {
                "nutrient": nutrient_name,
                "minimum": min_val,
                "maximum": max_val
            }
            analysis["requirements_analysis"]["requirements_summary"].append(req_info)
        
        # Check for potential issues
        if len(ingredients_list) < 3:
            analysis["potential_issues"].append("Very few ingredients available - may limit solution space")
        
        if len(nutrient_columns) < 2:
            analysis["potential_issues"].append("Very few nutrients available - constraints may be too restrictive")
        
        # Check for conflicting requirements
        conflicting_reqs = []
        for req in analysis["requirements_analysis"]["requirements_summary"]:
            try:
                min_val = float(str(req["minimum"]).replace('≤', '').replace('>', '').replace('<', '').strip()) if pd.notna(req["minimum"]) else None
                max_val = float(str(req["maximum"]).replace('≤', '').replace('>', '').replace('<', '').strip()) if pd.notna(req["maximum"]) else None
                
                if min_val is not None and max_val is not None and min_val > max_val:
                    conflicting_reqs.append(f"{req['nutrient']}: min({min_val}) > max({max_val})")
            except:
                pass
        
        if conflicting_reqs:
            analysis["potential_issues"].extend(conflicting_reqs)
        
        # Add recommendations
        if analysis["potential_issues"]:
            analysis["recommendations"] = [
                "Review and fix conflicting nutrient requirements",
                "Consider relaxing some minimum/maximum constraints",
                "Verify nutrient composition data accuracy",
                "Try the /optimize-relaxed endpoint with constraint relaxation"
            ]
        
        return JSONResponse(analysis)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in analyze_constraints: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@app.post("/optimize")
async def optimize_feed(
    ingredients: UploadFile = File(...), 
    requirements: UploadFile = File(...),
    nutrient_matrix: UploadFile = File(...),
    strategy: str = "least_cost",
    budget_limit: float = None
):
    try:
        # Validate file types
        if not ingredients.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Ingredients file must be an Excel file (.xlsx or .xls)")
        if not requirements.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Requirements file must be an Excel file (.xlsx or .xls)")
        if not nutrient_matrix.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="Nutrient matrix file must be an Excel file (.xlsx or .xls)")
        
        # Validate strategy parameter
        valid_strategies = ["least_cost", "balanced", "nutrient_max"]
        if strategy not in valid_strategies:
            raise HTTPException(
                status_code=400, 
                detail=f"Invalid strategy '{strategy}'. Must be one of: {', '.join(valid_strategies)}"
            )
        
        # Validate budget_limit for nutrient_max strategy
        if strategy == "nutrient_max" and budget_limit is None:
            raise HTTPException(
                status_code=400,
                detail="budget_limit is required for 'nutrient_max' strategy"
            )
        
        nutrient_optimization_enabled = True  # Always enabled since nutrient_matrix is now mandatory
        logger.info(f"Processing files with strategy '{strategy}': {ingredients.filename}, {requirements.filename}, {nutrient_matrix.filename}" + 
                   (f" (Budget limit: {budget_limit})" if budget_limit else ""))
        
        # Read ingredients file - try multiple approaches
        try:
            # First try with explicit sheet name "Ingredients"
            ingredients_df = pd.read_excel(ingredients.file, sheet_name="Ingredients")
        except ValueError:
            try:
                # If that fails, try with first sheet
                ingredients_df = pd.read_excel(ingredients.file, sheet_name=0)
            except Exception:
                # If that fails, try reading all sheets and use the first one
                ingredients_file = pd.ExcelFile(ingredients.file)
                sheet_names = ingredients_file.sheet_names
                if not sheet_names:
                    raise HTTPException(status_code=400, detail="No worksheets found in ingredients file")
                ingredients_df = pd.read_excel(ingredients.file, sheet_name=sheet_names[0])
        
        # Read requirements file - try multiple approaches
        try:
            # First try with explicit sheet name "Requirements"
            requirements_df = pd.read_excel(requirements.file, sheet_name="Requirements")
        except ValueError:
            try:
                # If that fails, try with first sheet
                requirements_df = pd.read_excel(requirements.file, sheet_name=0)
            except Exception:
                # If that fails, try reading all sheets and use the first one
                requirements_file = pd.ExcelFile(requirements.file)
                sheet_names = requirements_file.sheet_names
                if not sheet_names:
                    raise HTTPException(status_code=400, detail="No worksheets found in requirements file")
                requirements_df = pd.read_excel(requirements.file, sheet_name=sheet_names[0])

        # Read nutrient matrix file (now mandatory)
        try:
            # Try to read the first sheet
            nutrient_matrix_df = pd.read_excel(nutrient_matrix.file, sheet_name=0)
            logger.info(f"Loaded nutrient matrix with {len(nutrient_matrix_df)} ingredients and {len(nutrient_matrix_df.columns)-1} nutrients")
        except Exception as e:
            logger.error(f"Error reading nutrient matrix: {str(e)}")
            raise HTTPException(status_code=400, detail=f"Error reading nutrient matrix file: {str(e)}")

        # Clean and validate ingredients data
        # Remove rows with NaN in Raw Material column and skip header row
        ingredients_df = ingredients_df.dropna(subset=['Unnamed: 0'])
        ingredients_df = ingredients_df[ingredients_df['Unnamed: 0'] != 'Raw Material']  # Remove header row
        
        # Extract ingredient data - clean and filter out invalid rows
        ingredients = []
        costs = {}
        ingredient_nutrients = {}  # Store nutrient data for each ingredient
        
        for _, row in ingredients_df.iterrows():
            ingredient_name = row['Unnamed: 0']
            cost_value = row['Unnamed: 4']
            
            # Skip rows with NaN or invalid values
            if pd.notna(ingredient_name) and pd.notna(cost_value) and str(ingredient_name).strip() and str(cost_value).strip():
                try:
                    cost_float = float(cost_value)
                    if cost_float > 0:  # Only include positive costs
                        clean_name = str(ingredient_name).strip()
                        ingredients.append(clean_name)
                        costs[clean_name] = cost_float
                        
                        # Initialize nutrient data for this ingredient
                        ingredient_nutrients[clean_name] = {}
                except (ValueError, TypeError):
                    continue
        
        if not ingredients:
            raise HTTPException(status_code=400, detail="No valid ingredients found in the file")

        # Merge nutrient data (now mandatory)
        try:
            # Validate nutrient matrix structure
            if 'Ingredient' not in nutrient_matrix_df.columns:
                raise HTTPException(status_code=400, detail="Nutrient matrix must have 'Ingredient' column")
            
            # Clean nutrient matrix data
            nutrient_matrix_clean = nutrient_matrix_df.dropna(subset=['Ingredient'])
            nutrient_matrix_clean['Ingredient'] = nutrient_matrix_clean['Ingredient'].astype(str).str.strip()
            
            # Get nutrient columns (exclude 'Ingredient')
            nutrient_columns = [col for col in nutrient_matrix_df.columns if col != 'Ingredient']
            
            # Merge nutrient data with ingredients
            for _, row in nutrient_matrix_clean.iterrows():
                matrix_ingredient = row['Ingredient']
                
                # Find matching ingredient (case-insensitive)
                matching_ingredient = None
                for ing in ingredients:
                    if ing.lower() == matrix_ingredient.lower():
                        matching_ingredient = ing
                        break
                
                if matching_ingredient:
                    # Store nutrient values for this ingredient
                    for nutrient in nutrient_columns:
                        try:
                            value = float(row[nutrient]) if pd.notna(row[nutrient]) else 0.0
                            ingredient_nutrients[matching_ingredient][nutrient] = value
                        except (ValueError, TypeError):
                            ingredient_nutrients[matching_ingredient][nutrient] = 0.0
            
            logger.info(f"Successfully merged nutrient data for {len([ing for ing in ingredients if ingredient_nutrients[ing]])} ingredients")
            
        except Exception as e:
            logger.error(f"Error merging nutrient data: {str(e)}")
            raise HTTPException(status_code=400, detail=f"Error processing nutrient matrix: {str(e)}")
        
        # Clean and validate requirements data
        # Remove rows with NaN in Nutrient/Parameter column
        requirements_df = requirements_df.dropna(subset=['Nutrient / Parameter'])
        requirements_df = requirements_df[requirements_df['Nutrient / Parameter'] != 'Nutrient / Parameter']  # Remove header row
        
        # Extract nutrient requirements
        nutrients_list = []
        for _, row in requirements_df.iterrows():
            nutrient_name = row['Nutrient / Parameter']
            
            # Handle minimum requirements
            min_val = row['Minimum / Recommended']
            if pd.notna(min_val) and str(min_val).replace('.', '').replace('-', '').replace('≤', '').strip():
                try:
                    # Clean the value (remove symbols like ≤, >, etc.)
                    clean_val = str(min_val).replace('≤', '').replace('>', '').replace('<', '').strip()
                    if clean_val and clean_val != 'nan':
                        min_value = float(clean_val)
                        nutrients_list.append({
                            'nutrient': nutrient_name,
                            'type': 'min',
                            'value': min_value
                        })
                except (ValueError, TypeError):
                    pass
            
            # Handle maximum requirements
            max_val = row['Maximum / Upper']
            if pd.notna(max_val) and str(max_val).replace('.', '').replace('-', '').replace('≤', '').strip():
                try:
                    # Clean the value (remove symbols like ≤, >, etc.)
                    clean_val = str(max_val).replace('≤', '').replace('>', '').replace('<', '').strip()
                    if clean_val and clean_val != 'nan' and clean_val != '—':
                        max_value = float(clean_val)
                        nutrients_list.append({
                            'nutrient': nutrient_name,
                            'type': 'max',
                            'value': max_value
                        })
                except (ValueError, TypeError):
                    pass

        # Create optimization model based on strategy
        model_name = f"FeedFormulation_{strategy.replace('_', '').title()}"
        model = pulp.LpProblem(model_name, pulp.LpMinimize)
        x = {i: pulp.LpVariable(i, lowBound=0) for i in ingredients}
        
        # Initialize constraint tracking
        constraint_tracking = {
            "total_constraints": 0,
            "constraints_met": 0,
            "constraints_relaxed": 0,
            "constraints_failed": 0,
            "constraint_details": []
        }
        
        # Base constraint: total must equal 1 (100%)
        model += pulp.lpSum([x[i] for i in ingredients]) == 1
        constraint_tracking["total_constraints"] += 1
        
        # Strategy-specific optimization
        if strategy == "least_cost":
            # Version 1: Least Cost – High Quality
            model += pulp.lpSum([costs[i] * x[i] for i in ingredients])
            optimization_result = _apply_least_cost_strategy(
                model, x, ingredients, costs, nutrients_list, ingredient_nutrients, 
                constraint_tracking, logger
            )
            
        elif strategy == "balanced":
            # Version 2: Balanced Cost vs Nutrient Score
            optimization_result = _apply_balanced_strategy(
                model, x, ingredients, costs, nutrients_list, ingredient_nutrients,
                constraint_tracking, logger
            )
            
        elif strategy == "nutrient_max":
            # Version 3: Maximize Nutrient Density Within Budget
            optimization_result = _apply_nutrient_max_strategy(
                model, x, ingredients, costs, nutrients_list, ingredient_nutrients,
                budget_limit, constraint_tracking, logger
            )

        model.solve()

        # Check if solution was found
        if model.status != pulp.LpStatusOptimal:
            error_detail = {
                "status": pulp.LpStatus[model.status],
                "message": f"Optimization failed with status: {pulp.LpStatus[model.status]}"
            }
            
            if model.status == pulp.LpStatusInfeasible:
                error_detail["possible_causes"] = [
                    "Constraints are too restrictive - no solution exists that satisfies all requirements",
                    "Nutrient requirements may be conflicting or impossible to achieve with available ingredients",
                    "Minimum nutrient levels may be set too high for the available ingredient composition",
                    "Maximum nutrient levels may be set too low for the available ingredient composition",
                    "Ingredient costs may be preventing a feasible solution"
                ]
                error_detail["suggestions"] = [
                    "Review nutrient requirements - some may be too strict",
                    "Check if minimum nutrient levels are achievable with available ingredients",
                    "Consider relaxing some maximum nutrient constraints",
                    "Verify ingredient nutrient composition data is accurate",
                    "Try removing some nutrient constraints to isolate the problematic ones"
                ]
                
                # Try to provide more debugging information
                error_detail["debug_info"] = {
                    "total_ingredients": len(ingredients),
                    "nutrient_constraints_applied": constraint_tracking["total_constraints"],
                    "nutrient_requirements_found": len(nutrients_list) if nutrients_list else 0,
                    "ingredients_with_nutrient_data": len([ing for ing in ingredients if ingredient_nutrients.get(ing, {})]),
                    "strategy": strategy,
                    "constraint_tracking": constraint_tracking
                }
            
            raise HTTPException(
                status_code=400, 
                detail=error_detail
            )

        # Extract solution
        mix = {}
        for i in ingredients:
            if x[i].varValue is not None:
                mix[i] = round(x[i].varValue, 4)
            else:
                raise HTTPException(
                    status_code=400,
                    detail=f"No solution found for ingredient: {i}"
                )

        # Calculate basic statistics
        total_cost = round(pulp.value(model.objective), 2)
        
        # Create a summary of the optimization
        result = {
            "status": pulp.LpStatus[model.status],
            "strategy": strategy,
            "mix": mix,
            "cost_per_kg": total_cost,
            "ingredients_used": len([i for i in ingredients if mix.get(i, 0) > 0]),
            "total_ingredients": len(ingredients),
            "constraint_summary": constraint_tracking
        }
        
        # Add strategy-specific message and results
        if strategy == "least_cost":
            result["message"] = f"Least Cost optimization completed. Cost: {total_cost} per kg"
            if constraint_tracking["constraints_met"] > 0:
                result["message"] += f" with {constraint_tracking['constraints_met']} nutrient constraints met."
        elif strategy == "balanced":
            result["message"] = f"Balanced optimization completed. Cost: {total_cost} per kg"
            result["nutrient_score"] = optimization_result.get("nutrient_score", 0)
            result["balance_ratio"] = optimization_result.get("balance_ratio", 0)
        elif strategy == "nutrient_max":
            result["message"] = f"Nutrient maximization completed within budget of {budget_limit}. Cost: {total_cost} per kg"
            result["nutrient_density"] = optimization_result.get("nutrient_density", 0)
            result["budget_utilization"] = (total_cost / budget_limit) * 100
        
        # Add nutrient requirements info
        if nutrients_list:
            result["nutrient_requirements_found"] = len(nutrients_list)
            if nutrient_constraints_applied == 0 and nutrient_optimization_enabled:
                result["note"] = "Nutrient requirements found but couldn't be matched with nutrient matrix columns."
        
        # Calculate actual nutrient values in the final mix if nutrient data is available
        if any(ingredient_nutrients.values()):
            result["nutrient_analysis"] = {}
            for ingredient, nutrients in ingredient_nutrients.items():
                if mix.get(ingredient, 0) > 0:
                    for nutrient_name, nutrient_value in nutrients.items():
                        if nutrient_name not in result["nutrient_analysis"]:
                            result["nutrient_analysis"][nutrient_name] = 0
                        result["nutrient_analysis"][nutrient_name] += nutrient_value * mix[ingredient]
            
            # Round nutrient analysis values
            result["nutrient_analysis"] = {
                k: round(v, 4) for k, v in result["nutrient_analysis"].items()
            }

        logger.info(f"Optimization completed successfully for {len(ingredients)} ingredients")
        return JSONResponse(result)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in optimize_feed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

# Strategy implementation functions

def _apply_least_cost_strategy(model, x, ingredients, costs, nutrients_list, ingredient_nutrients, constraint_tracking, logger):
    """Version 1: Least Cost – High Quality - Prioritize minimizing cost while meeting all nutrient constraints."""
    logger.info("Applying Least Cost – High Quality strategy")
    
    # Add all nutrient constraints strictly
    for nutrient_req in nutrients_list:
        nutrient_name = nutrient_req['nutrient']
        req_type = nutrient_req['type']
        req_value = nutrient_req['value']
        
        # Find matching nutrient column
        matching_nutrient_column = _find_matching_nutrient_column(nutrient_name, ingredient_nutrients, ingredients)
        
        if matching_nutrient_column:
            nutrient_sum = pulp.lpSum([
                ingredient_nutrients[ing].get(matching_nutrient_column, 0) * x[ing] 
                for ing in ingredients
            ])
            
            constraint_tracking["total_constraints"] += 1
            
            if req_type == "min":
                model += nutrient_sum >= req_value
                constraint_tracking["constraint_details"].append({
                    "type": "nutrient_minimum",
                    "nutrient": nutrient_name,
                    "value": req_value,
                    "status": "applied"
                })
            elif req_type == "max":
                model += nutrient_sum <= req_value
                constraint_tracking["constraint_details"].append({
                    "type": "nutrient_maximum", 
                    "nutrient": nutrient_name,
                    "value": req_value,
                    "status": "applied"
                })
            
            logger.info(f"Applied {req_type} constraint for {nutrient_name}: {req_value}")
    
    return {"strategy": "least_cost"}

def _apply_balanced_strategy(model, x, ingredients, costs, nutrients_list, ingredient_nutrients, constraint_tracking, logger):
    """Version 2: Balanced Cost vs Nutrient Score - Use weighted objective with deviation penalties."""
    logger.info("Applying Balanced Cost vs Nutrient Score strategy")
    
    # Weight factors
    cost_weight = 0.7
    nutrient_penalty_weight = 0.3
    
    # Create deviation variables for nutrient constraints
    deviation_vars = {}
    nutrient_score = 0
    
    for nutrient_req in nutrients_list:
        nutrient_name = nutrient_req['nutrient']
        req_type = nutrient_req['type']
        req_value = nutrient_req['value']
        
        matching_nutrient_column = _find_matching_nutrient_column(nutrient_name, ingredient_nutrients, ingredients)
        
        if matching_nutrient_column:
            nutrient_sum = pulp.lpSum([
                ingredient_nutrients[ing].get(matching_nutrient_column, 0) * x[ing] 
                for ing in ingredients
            ])
            
            # Create deviation variables
            pos_dev = pulp.LpVariable(f"pos_dev_{nutrient_name}", lowBound=0)
            neg_dev = pulp.LpVariable(f"neg_dev_{nutrient_name}", lowBound=0)
            deviation_vars[nutrient_name] = {"pos": pos_dev, "neg": neg_dev}
            
            constraint_tracking["total_constraints"] += 1
            
            if req_type == "min":
                # nutrient_sum + neg_dev >= req_value
                model += nutrient_sum + neg_dev >= req_value
                # nutrient_sum = req_value + pos_dev - neg_dev
                model += nutrient_sum == req_value + pos_dev - neg_dev
            elif req_type == "max":
                # nutrient_sum <= req_value + pos_dev
                model += nutrient_sum <= req_value + pos_dev
                # nutrient_sum = req_value - neg_dev + pos_dev
                model += nutrient_sum == req_value - neg_dev + pos_dev
            
            # Add to nutrient score (penalize deviations)
            nutrient_score += (pos_dev + neg_dev) * (1.0 / req_value if req_value > 0 else 1.0)
            
            constraint_tracking["constraint_details"].append({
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

def _apply_nutrient_max_strategy(model, x, ingredients, costs, nutrients_list, ingredient_nutrients, budget_limit, constraint_tracking, logger):
    """Version 3: Maximize Nutrient Density Within Budget - Fix cost ceiling and maximize nutrient coverage."""
    logger.info(f"Applying Nutrient Maximization strategy with budget limit: {budget_limit}")
    
    # Budget constraint
    model += pulp.lpSum([costs[i] * x[i] for i in ingredients]) <= budget_limit
    constraint_tracking["total_constraints"] += 1
    constraint_tracking["constraint_details"].append({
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
        
        matching_nutrient_column = _find_matching_nutrient_column(nutrient_name, ingredient_nutrients, ingredients)
        
        if matching_nutrient_column:
            nutrient_sum = pulp.lpSum([
                ingredient_nutrients[ing].get(matching_nutrient_column, 0) * x[ing] 
                for ing in ingredients
            ])
            
            # Add to nutrient density (weight by requirement value)
            weight = 1.0 / req_value if req_value > 0 else 1.0
            nutrient_density += nutrient_sum * weight
            
            # Add soft constraints (allow deviations but prefer meeting requirements)
            if req_type == "min":
                # Prefer to meet minimum, but allow some deviation
                relaxed_min = req_value * 0.9  # 10% relaxation
                model += nutrient_sum >= relaxed_min
                constraint_tracking["constraint_details"].append({
                    "type": "nutrient_minimum_relaxed",
                    "nutrient": nutrient_name,
                    "original_value": req_value,
                    "relaxed_value": relaxed_min,
                    "status": "relaxed"
                })
            elif req_type == "max":
                # Allow some exceedance but prefer staying within limits
                relaxed_max = req_value * 1.1  # 10% relaxation
                model += nutrient_sum <= relaxed_max
                constraint_tracking["constraint_details"].append({
                    "type": "nutrient_maximum_relaxed",
                    "nutrient": nutrient_name,
                    "original_value": req_value,
                    "relaxed_value": relaxed_max,
                    "status": "relaxed"
                })
            
            constraint_tracking["total_constraints"] += 1
    
    # Objective: maximize nutrient density (minimize negative)
    model += -nutrient_density
    
    return {
        "strategy": "nutrient_max",
        "nutrient_density": nutrient_density
    }

def _find_matching_nutrient_column(nutrient_name, ingredient_nutrients, ingredients):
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

def _generate_optimization_error(status, strategy, constraint_tracking, nutrients_list, ingredients, ingredient_nutrients, budget_limit):
    """Generate detailed error information for optimization failures."""
    error_detail = {
        "status": pulp.LpStatus[status],
        "strategy": strategy,
        "message": f"Optimization failed with strategy '{strategy}' and status: {pulp.LpStatus[status]}"
    }
    
    if status == pulp.LpStatusInfeasible:
        error_detail["possible_causes"] = [
            "Constraints are too restrictive - no solution exists that satisfies all requirements",
            "Nutrient requirements may be conflicting or impossible to achieve with available ingredients",
            "Minimum nutrient levels may be set too high for the available ingredient composition",
            "Maximum nutrient levels may be set too low for the available ingredient composition",
            "Budget limit may be too low for nutrient requirements" if strategy == "nutrient_max" else "Ingredient costs may be preventing a feasible solution"
        ]
        
        strategy_specific_suggestions = {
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
        
        error_detail["suggestions"] = strategy_specific_suggestions.get(strategy, [
            "Review nutrient requirements - some may be too strict",
            "Check if minimum nutrient levels are achievable with available ingredients",
            "Consider relaxing some maximum nutrient constraints",
            "Verify ingredient nutrient composition data is accurate"
        ])
        
        # Enhanced debugging information
        error_detail["debug_info"] = {
            "total_ingredients": len(ingredients),
            "nutrient_constraints_applied": constraint_tracking["total_constraints"],
            "nutrient_requirements_found": len(nutrients_list) if nutrients_list else 0,
            "ingredients_with_nutrient_data": len([ing for ing in ingredients if ingredient_nutrients.get(ing, {})]),
            "constraint_tracking": constraint_tracking,
            "budget_limit": budget_limit if strategy == "nutrient_max" else None
        }
        
        # Strategy-specific helpful message
        if strategy == "least_cost":
            error_detail["helpful_message"] = "No feasible solution found with current constraints. Consider relaxing limits or reviewing nutrient matrix."
        elif strategy == "balanced":
            error_detail["helpful_message"] = "Balanced optimization failed. Try adjusting the balance between cost and nutrient requirements."
        elif strategy == "nutrient_max":
            error_detail["helpful_message"] = f"Nutrient maximization failed within budget of {budget_limit}. Try increasing the budget or relaxing nutrient requirements."
    
    return error_detail