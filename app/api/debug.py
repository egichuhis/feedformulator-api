"""
Debug and analysis API endpoints.
"""
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
import pandas as pd

from app.models.schemas import DebugResponse, ConstraintAnalysisResponse
from app.utils.file_parser import (
    ExcelFileParser, IngredientsParser, RequirementsParser, NutrientMatrixParser
)
from app.core.logging_config import logger

router = APIRouter(prefix="/api/v1", tags=["debug"])


@router.post("/debug-sheets", response_model=DebugResponse)
async def debug_sheets(
    ingredients: UploadFile = File(...), 
    requirements: UploadFile = File(...),
    nutrient_matrix: UploadFile = File(...)
):
    """
    Debug Excel file parsing to inspect sheet structure and parsed data.
    Useful for troubleshooting file format issues.
    """
    try:
        # Validate file types
        ExcelFileParser.validate_file_type(ingredients.filename)
        ExcelFileParser.validate_file_type(requirements.filename)
        ExcelFileParser.validate_file_type(nutrient_matrix.filename)
        
        logger.info(f"Debug parsing files: {ingredients.filename}, {requirements.filename}, {nutrient_matrix.filename}")
        
        # Parse ingredients file
        try:
            ingredients_df = ExcelFileParser.read_excel_with_fallback(ingredients.file, "Ingredients")
            ingredients_summary = {
                "filename": ingredients.filename,
                "shape": ingredients_df.shape,
                "columns": list(ingredients_df.columns),
                "sample_data": ingredients_df.head(3).to_dict('records'),
                "parsing_status": "success"
            }
        except Exception as e:
            ingredients_summary = {
                "filename": ingredients.filename,
                "error": str(e),
                "parsing_status": "failed"
            }
        
        # Parse requirements file
        try:
            requirements_df = ExcelFileParser.read_excel_with_fallback(requirements.file, "Requirements")
            requirements_summary = {
                "filename": requirements.filename,
                "shape": requirements_df.shape,
                "columns": list(requirements_df.columns),
                "sample_data": requirements_df.head(3).to_dict('records'),
                "parsing_status": "success"
            }
        except Exception as e:
            requirements_summary = {
                "filename": requirements.filename,
                "error": str(e),
                "parsing_status": "failed"
            }
        
        # Parse nutrient matrix file
        try:
            nutrient_matrix_df = ExcelFileParser.read_excel_with_fallback(nutrient_matrix.file, 0)
            nutrient_matrix_summary = {
                "filename": nutrient_matrix.filename,
                "shape": nutrient_matrix_df.shape,
                "columns": list(nutrient_matrix_df.columns),
                "sample_data": nutrient_matrix_df.head(3).to_dict('records'),
                "parsing_status": "success"
            }
        except Exception as e:
            nutrient_matrix_summary = {
                "filename": nutrient_matrix.filename,
                "error": str(e),
                "parsing_status": "failed"
            }
        
        # Determine overall status
        all_success = all([
            ingredients_summary["parsing_status"] == "success",
            requirements_summary["parsing_status"] == "success",
            nutrient_matrix_summary["parsing_status"] == "success"
        ])
        
        parsing_status = "success" if all_success else "partial_failure"
        
        # Generate recommendations
        recommendations = []
        if ingredients_summary["parsing_status"] != "success":
            recommendations.append("Check ingredients file format and ensure it has the expected structure")
        if requirements_summary["parsing_status"] != "success":
            recommendations.append("Check requirements file format and ensure it has 'Nutrient / Parameter' column")
        if nutrient_matrix_summary["parsing_status"] != "success":
            recommendations.append("Check nutrient matrix file format and ensure it has 'Ingredient' column")
        
        if not recommendations:
            recommendations = ["All files parsed successfully. You can proceed with optimization."]
        
        return JSONResponse({
            "ingredients_summary": ingredients_summary,
            "requirements_summary": requirements_summary,
            "nutrient_matrix_summary": nutrient_matrix_summary,
            "parsing_status": parsing_status,
            "recommendations": recommendations
        })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in debug_sheets: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/analyze-constraints", response_model=ConstraintAnalysisResponse)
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
        ExcelFileParser.validate_file_type(ingredients.filename)
        ExcelFileParser.validate_file_type(requirements.filename)
        ExcelFileParser.validate_file_type(nutrient_matrix.filename)
        
        logger.info("Analyzing constraints for potential infeasibility issues")
        
        # Parse files (simplified version for analysis)
        try:
            ingredients_list, _, _ = IngredientsParser.parse_ingredients(ingredients.file)
        except Exception as e:
            logger.error(f"Error parsing ingredients for analysis: {str(e)}")
            ingredients_list = []
        
        try:
            nutrient_matrix_df, nutrient_columns = NutrientMatrixParser.parse_nutrient_matrix(nutrient_matrix.file)
        except Exception as e:
            logger.error(f"Error parsing nutrient matrix for analysis: {str(e)}")
            nutrient_columns = []
        
        try:
            requirements_df = ExcelFileParser.read_excel_with_fallback(requirements.file, "Requirements")
            requirements_df = requirements_df.dropna(subset=['Nutrient / Parameter'])
            requirements_df = requirements_df[requirements_df['Nutrient / Parameter'] != 'Nutrient / Parameter']
        except Exception as e:
            logger.error(f"Error parsing requirements for analysis: {str(e)}")
            requirements_df = pd.DataFrame()
        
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
        else:
            analysis["recommendations"] = [
                "No obvious issues found. Try optimization with the 'least_cost' strategy first.",
                "If optimization fails, try the 'balanced' strategy to allow some constraint flexibility."
            ]
        
        return JSONResponse(analysis)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in analyze_constraints: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")
