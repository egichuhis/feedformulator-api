"""
File parsing utilities for Excel files.
"""
import pandas as pd
from typing import Dict, List, Tuple, Optional, Any
from fastapi import HTTPException
from app.core.config import settings
from app.core.logging_config import logger


class ExcelFileParser:
    """Utility class for parsing Excel files."""
    
    @staticmethod
    def read_excel_with_fallback(file, sheet_name: Optional[str] = None) -> pd.DataFrame:
        """
        Read Excel file with multiple fallback strategies.
        
        Args:
            file: Excel file object
            sheet_name: Preferred sheet name
            
        Returns:
            pd.DataFrame: Parsed Excel data
            
        Raises:
            HTTPException: If file cannot be parsed
        """
        try:
            # First try with explicit sheet name
            if sheet_name:
                return pd.read_excel(file, sheet_name=sheet_name)
        except ValueError:
            pass
        
        try:
            # Try with first sheet (index 0)
            return pd.read_excel(file, sheet_name=0)
        except Exception:
            pass
        
        try:
            # Try reading all sheets and use the first one
            excel_file = pd.ExcelFile(file)
            sheet_names = excel_file.sheet_names
            if not sheet_names:
                raise HTTPException(status_code=400, detail="No worksheets found in file")
            return pd.read_excel(file, sheet_name=sheet_names[0])
        except Exception as e:
            logger.error(f"Error reading Excel file: {str(e)}")
            raise HTTPException(status_code=400, detail=f"Error reading Excel file: {str(e)}")
    
    @staticmethod
    def validate_file_type(filename: str) -> None:
        """
        Validate that the file is an Excel file.
        
        Args:
            filename: Name of the uploaded file
            
        Raises:
            HTTPException: If file type is not supported
        """
        if not filename.endswith(tuple(settings.SUPPORTED_FILE_EXTENSIONS)):
            raise HTTPException(
                status_code=400, 
                detail=f"File must be an Excel file ({', '.join(settings.SUPPORTED_FILE_EXTENSIONS)})"
            )


class IngredientsParser:
    """Parser for ingredients Excel files."""
    
    @staticmethod
    def parse_ingredients(file) -> Tuple[List[str], Dict[str, float]]:
        """
        Parse ingredients file to extract ingredient names and costs.
        
        Args:
            file: Ingredients Excel file
            
        Returns:
            Tuple of (ingredient_names, costs_dict)
            
        Raises:
            HTTPException: If parsing fails
        """
        try:
            # Read ingredients file with fallback strategies
            ingredients_df = ExcelFileParser.read_excel_with_fallback(file, "Ingredients")
            
            # Clean and validate data
            ingredients_df = ingredients_df.dropna(subset=['Unnamed: 0'])
            ingredients_df = ingredients_df[ingredients_df['Unnamed: 0'] != 'Raw Material']
            
            # Extract ingredient data
            ingredients = []
            costs = {}
            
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
                    except (ValueError, TypeError):
                        continue
            
            if not ingredients:
                raise HTTPException(status_code=400, detail="No valid ingredients found in the file")
            
            logger.info(f"Parsed {len(ingredients)} ingredients from ingredients file")
            return ingredients, costs
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error parsing ingredients file: {str(e)}")
            raise HTTPException(status_code=400, detail=f"Error parsing ingredients file: {str(e)}")


class RequirementsParser:
    """Parser for requirements Excel files."""
    
    @staticmethod
    def parse_requirements(file) -> List[Dict[str, Any]]:
        """
        Parse requirements file to extract nutrient requirements.
        
        Args:
            file: Requirements Excel file
            
        Returns:
            List of nutrient requirement dictionaries
            
        Raises:
            HTTPException: If parsing fails
        """
        try:
            # Read requirements file with fallback strategies
            requirements_df = ExcelFileParser.read_excel_with_fallback(file, "Requirements")
            
            # Clean and validate data
            requirements_df = requirements_df.dropna(subset=['Nutrient / Parameter'])
            requirements_df = requirements_df[requirements_df['Nutrient / Parameter'] != 'Nutrient / Parameter']
            
            # Extract nutrient requirements
            nutrients_list = []
            
            for _, row in requirements_df.iterrows():
                nutrient_name = row['Nutrient / Parameter']
                
                # Handle minimum requirements
                min_val = row['Minimum / Recommended']
                if pd.notna(min_val) and str(min_val).replace('.', '').replace('-', '').replace('≤', '').strip():
                    try:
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
            
            logger.info(f"Parsed {len(nutrients_list)} nutrient requirements from requirements file")
            return nutrients_list
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error parsing requirements file: {str(e)}")
            raise HTTPException(status_code=400, detail=f"Error parsing requirements file: {str(e)}")


class NutrientMatrixParser:
    """Parser for nutrient matrix Excel files."""
    
    @staticmethod
    def parse_nutrient_matrix(file) -> Tuple[pd.DataFrame, List[str]]:
        """
        Parse nutrient matrix file.
        
        Args:
            file: Nutrient matrix Excel file
            
        Returns:
            Tuple of (nutrient_matrix_df, nutrient_columns)
            
        Raises:
            HTTPException: If parsing fails
        """
        try:
            # Read nutrient matrix file
            nutrient_matrix_df = ExcelFileParser.read_excel_with_fallback(file, 0)
            
            # Validate structure
            if 'Ingredient' not in nutrient_matrix_df.columns:
                raise HTTPException(status_code=400, detail="Nutrient matrix must have 'Ingredient' column")
            
            # Get nutrient columns (exclude 'Ingredient')
            nutrient_columns = [col for col in nutrient_matrix_df.columns if col != 'Ingredient']
            
            logger.info(f"Parsed nutrient matrix with {len(nutrient_matrix_df)} ingredients and {len(nutrient_columns)} nutrients")
            return nutrient_matrix_df, nutrient_columns
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error parsing nutrient matrix file: {str(e)}")
            raise HTTPException(status_code=400, detail=f"Error parsing nutrient matrix file: {str(e)}")
    
    @staticmethod
    def merge_nutrient_data(ingredients: List[str], nutrient_matrix_df: pd.DataFrame) -> Dict[str, Dict[str, float]]:
        """
        Merge nutrient data with ingredients.
        
        Args:
            ingredients: List of ingredient names
            nutrient_matrix_df: Nutrient matrix DataFrame
            
        Returns:
            Dictionary mapping ingredients to their nutrient compositions
            
        Raises:
            HTTPException: If merging fails
        """
        try:
            # Clean nutrient matrix data
            nutrient_matrix_clean = nutrient_matrix_df.dropna(subset=['Ingredient'])
            nutrient_matrix_clean['Ingredient'] = nutrient_matrix_clean['Ingredient'].astype(str).str.strip()
            
            # Get nutrient columns
            nutrient_columns = [col for col in nutrient_matrix_df.columns if col != 'Ingredient']
            
            # Initialize ingredient nutrients dictionary
            ingredient_nutrients = {}
            for ingredient in ingredients:
                ingredient_nutrients[ingredient] = {}
            
            # Merge nutrient data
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
            
            matched_ingredients = len([ing for ing in ingredients if ingredient_nutrients[ing]])
            logger.info(f"Successfully merged nutrient data for {matched_ingredients} ingredients")
            
            return ingredient_nutrients
            
        except Exception as e:
            logger.error(f"Error merging nutrient data: {str(e)}")
            raise HTTPException(status_code=400, detail=f"Error processing nutrient matrix: {str(e)}")
