"""
Application configuration and constants.
"""
import os
from typing import List


class Settings:
    """Application settings and configuration."""
    
    # API Configuration
    API_TITLE: str = "Feed Formulator API"
    API_DESCRIPTION: str = "API for optimizing feed formulations using linear programming"
    API_VERSION: str = "1.0.0"
    
    # Environment Configuration
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = ENVIRONMENT != "production"
    
    # CORS Configuration
    ALLOWED_ORIGINS: List[str] = os.getenv("ALLOWED_ORIGINS", "*").split(",")
    
    # Logging Configuration
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    
    # Optimization Configuration
    VALID_STRATEGIES: List[str] = ["least_cost", "balanced", "nutrient_max"]
    
    # Strategy-specific defaults
    BALANCED_COST_WEIGHT: float = 0.7
    BALANCED_NUTRIENT_WEIGHT: float = 0.3
    NUTRIENT_MAX_RELAXATION: float = 0.1  # 10% relaxation
    
    # File Processing Configuration
    SUPPORTED_FILE_EXTENSIONS: List[str] = [".xlsx", ".xls"]
    MAX_FILE_SIZE: int = 10 * 1024 * 1024  # 10MB
    
    # Excel Processing Configuration
    DEFAULT_SHEET_NAMES: List[str] = ["Ingredients", "Requirements", "NutrientMatrix", "Sheet1"]
    
    # Nutrient Matching Configuration
    NUTRIENT_MATCHING_TOLERANCE: float = 0.1  # 10% tolerance for nutrient matching


# Global settings instance
settings = Settings()
