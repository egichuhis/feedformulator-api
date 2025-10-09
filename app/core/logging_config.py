"""
Logging configuration for the application.
"""
import logging
import sys
from app.core.config import settings


def setup_logging() -> logging.Logger:
    """
    Set up application logging configuration.
    
    Returns:
        logging.Logger: Configured logger instance
    """
    # Configure root logger
    logging.basicConfig(
        level=getattr(logging, settings.LOG_LEVEL.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )
    
    # Create application logger
    logger = logging.getLogger("feed-formulator-api")
    
    # Set specific log levels for third-party libraries
    logging.getLogger("pulp").setLevel(logging.WARNING)
    logging.getLogger("pandas").setLevel(logging.WARNING)
    
    return logger


# Global logger instance
logger = setup_logging()
