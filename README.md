# Feed Formulator API

A FastAPI-based service for optimizing animal feed formulations using linear programming. The API supports multiple optimization strategies and provides comprehensive error handling and debugging tools.

## Features

- **Multiple Optimization Strategies**: Least cost, balanced cost-nutrient, and nutrient maximization
- **Excel File Processing**: Handles ingredients, requirements, and nutrient matrix files
- **Comprehensive Error Handling**: Detailed diagnostics for infeasible solutions
- **Modular Architecture**: Clean, scalable codebase with separation of concerns
- **RESTful API**: Auto-generated documentation and multiple endpoint versions

## Quick Start

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd feed-formulator-api

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run the application
uvicorn main:app --reload
```

The API will be available at `http://localhost:8000` with interactive documentation at `http://localhost:8000/docs`.

## API Endpoints

All endpoints are available under the versioned API prefix `/api/v1/`.

- `GET /api/v1/` - Root endpoint with health status
- `GET /api/v1/health` - Health check endpoint for monitoring
- `GET /api/v1/docs` - Interactive API documentation (Swagger UI) when running in DEBUG mode
- `POST /api/v1/optimize` - Optimize feed formulation with enhanced features
- `POST /api/v1/debug-sheets` - Debug Excel file parsing
- `POST /api/v1/analyze-constraints` - Analyze constraints for potential infeasibility issues
- `POST /api/v1/optimize-relaxed` - Optimize with relaxed constraints

## Optimization Strategies

### 🧪 Strategy 1: Least Cost – High Quality (`least_cost`)
- **Goal**: Minimize cost while meeting ALL nutrient constraints strictly
- **Use Case**: Standard feed formulation where quality is non-negotiable
- **Behavior**: Fails if any constraint cannot be met
- **Error Message**: "No feasible solution found with current constraints. Consider relaxing limits or reviewing nutrient matrix."

### ⚖️ Strategy 2: Balanced Cost vs Nutrient Score (`balanced`)
- **Goal**: Balance cost minimization with nutrient requirement satisfaction
- **Use Case**: When some nutrient flexibility is acceptable for cost savings
- **Behavior**: Allows small deviations from constraints with penalties
- **Features**: Weighted objective function (70% cost, 30% nutrient penalties)

### 🚀 Strategy 3: Maximize Nutrient Density Within Budget (`nutrient_max`)
- **Goal**: Maximize nutrient coverage within a fixed cost budget
- **Use Case**: Premium feeds or performance-focused formulations
- **Behavior**: Relaxes constraints by 10% and maximizes nutrient density
- **Requires**: `budget_limit` parameter (e.g., 30 KES/kg)

## File Format Requirements

### Ingredients File
Excel file with columns:
- Raw Material names
- Cost information
- Any other ingredient-specific data

### Requirements File
Excel file with columns:
- Nutrient/Parameter names
- Minimum/Recommended values
- Maximum/Upper values

### Nutrient Matrix File (Required)
Excel file with columns:
- Ingredient names
- Nutrient composition data (e.g., Protein (%), Fiber (%), Calcium (%), etc.)

## Usage Examples

### Basic Optimization (Least Cost)
```bash
curl -X POST "http://localhost:8000/api/v1/optimize" \
  -F "ingredients=@ingredients.xlsx" \
  -F "requirements=@requirements.xlsx" \
  -F "nutrient_matrix=@nutrient_matrix.xlsx" \
  -F "strategy=least_cost"
```

### Balanced Optimization
```bash
curl -X POST "http://localhost:8000/api/v1/optimize" \
  -F "ingredients=@ingredients.xlsx" \
  -F "requirements=@requirements.xlsx" \
  -F "nutrient_matrix=@nutrient_matrix.xlsx" \
  -F "strategy=balanced"
```

### Nutrient Maximization with Budget
```bash
curl -X POST "http://localhost:8000/api/v1/optimize" \
  -F "ingredients=@ingredients.xlsx" \
  -F "requirements=@requirements.xlsx" \
  -F "nutrient_matrix=@nutrient_matrix.xlsx" \
  -F "strategy=nutrient_max" \
  -F "budget_limit=30.0"
```

## Project Architecture

The application follows a **layered architecture** pattern with clear separation of concerns:

```
app/
├── api/                    # API layer (routers and endpoints)
│   ├── health.py          # Health check endpoints
│   ├── optimization.py    # Optimization endpoints  
│   └── debug.py           # Debug and analysis endpoints
├── core/                  # Configuration and setup
│   ├── config.py          # Application settings
│   └── logging_config.py  # Logging configuration
├── models/                # Data models and schemas
│   └── schemas.py         # Pydantic models
├── services/              # Business logic
│   └── optimization_service.py  # Optimization algorithms
└── utils/                 # Utility functions
    └── file_parser.py     # Excel file parsing
```

### Key Design Principles

1. **Separation of Concerns**: Each layer has a single, well-defined responsibility
2. **Modularity**: Each module can be developed, tested, and maintained independently
3. **Scalability**: Easy to add new optimization strategies and API endpoints
4. **Maintainability**: Clear code organization with comprehensive error handling
5. **Backward Compatibility**: Legacy endpoints maintained for existing integrations

## Error Handling

### Handling Infeasible Solutions

When optimization fails with "Infeasible" status, the API provides:

1. **Detailed Error Analysis**: Possible causes and suggestions for fixing infeasible solutions
2. **Constraint Analysis**: Use `/analyze-constraints` endpoint to identify problematic constraints
3. **Relaxed Optimization**: Use `/optimize-relaxed` endpoint with constraint relaxation
4. **Debug Information**: Statistics about ingredients, constraints, and nutrient data

**Common Causes of Infeasible Solutions:**
- Conflicting nutrient requirements (minimum > maximum)
- Overly restrictive constraints
- Insufficient ingredient variety
- Inaccurate nutrient composition data
- Impossible nutrient combinations

## Deployment

### Local Development
```bash
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

### Production Deployment (Render)

#### Option 1: Using render.yaml (Recommended)
1. Connect your GitHub repository to Render
2. Render will automatically detect `render.yaml` and deploy

#### Option 2: Manual Configuration
1. Create a new Web Service on Render
2. Connect your GitHub repository
3. Use these settings:
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`

### Environment Variables
- `ENVIRONMENT`: Application environment (development/production)
- `ALLOWED_ORIGINS`: CORS allowed origins
- `LOG_LEVEL`: Logging level

## Configuration

### Strategy Configuration
- `BALANCED_COST_WEIGHT`: Weight for cost in balanced strategy (default: 0.7)
- `BALANCED_NUTRIENT_WEIGHT`: Weight for nutrients in balanced strategy (default: 0.3)
- `NUTRIENT_MAX_RELAXATION`: Constraint relaxation for nutrient_max strategy (default: 0.1)

## Dependencies

- **FastAPI**: Modern, fast web framework for building APIs
- **PuLP**: Python linear programming library
- **Pandas**: Data manipulation and analysis
- **OpenPyXL**: Excel file processing
- **Pydantic**: Data validation using Python type annotations

## Tests

There are pytest tests that validate the Excel parsers and run a small end-to-end optimization using the sample files in `app/testfiles`.

To run tests (from project root):

```bash
# create and activate a virtualenv, if needed
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install pytest
pytest -q
```

If you want only parser tests:

```bash
pytest -q tests/test_parsers.py
```

## Production Considerations

- API documentation is disabled in production
- CORS origins should be configured for security
- Modular structure supports easy scaling and maintenance
- File uploads are processed in memory (consider size limits)
- Linear programming solver may have performance limits with large datasets

## Future Enhancements

The modular architecture supports easy addition of:
- New optimization strategies
- Additional file formats
- Database integration
- Caching layer
- Authentication/authorization
- API versioning
- Microservices architecture

## License

[Add your license information here]

## Contributing

[Add contribution guidelines here]