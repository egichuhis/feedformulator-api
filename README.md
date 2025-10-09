# Feed Formulator API

A FastAPI-based service for optimizing feed formulations using linear programming.

## Features

- Excel file upload and processing
- Feed optimization using linear programming (PuLP)
- Cost minimization
- Nutrient constraint handling (when composition data is available)
- RESTful API with automatic documentation

## API Endpoints

- `GET /` - Root endpoint with health status
- `GET /health` - Health check endpoint for monitoring
- `GET /docs` - Interactive API documentation (Swagger UI)
- `POST /optimize` - Optimize feed formulation (requires 3 files)
- `POST /debug-sheets` - Debug Excel file parsing (requires 3 files)
- `POST /analyze-constraints` - Analyze constraints for potential infeasibility issues
- `POST /optimize-relaxed` - Optimize with relaxed constraints (handles infeasible solutions)

## Deployment on Render

### Option 1: Using render.yaml (Recommended)

1. Push your code to a Git repository (GitHub, GitLab, etc.)
2. Connect your repository to Render
3. Render will automatically detect the `render.yaml` file and deploy your service

### Option 2: Manual Setup

1. Create a new Web Service on Render
2. Connect your Git repository
3. Configure the service:
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/health`

## Environment Variables

- `ENVIRONMENT` - Set to "production" to disable API docs in production
- `ALLOWED_ORIGINS` - Comma-separated list of allowed CORS origins (default: "*")
- `PORT` - Port number (automatically set by Render)

## Local Development

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Run the development server:
   ```bash
   uvicorn main:app --reload
   ```

3. Access the API documentation at `http://localhost:8000/docs`

## File Format Requirements

### Ingredients File (Required)
Excel file with columns:
- Raw Material names (in 'Unnamed: 0' column)
- Cost per unit (in 'Unnamed: 4' column)

### Requirements File (Required)
Excel file with columns:
- Nutrient/Parameter names
- Minimum/Recommended values
- Maximum/Upper values

### Nutrient Matrix File (Required)
Excel file with columns:
- Ingredient names
- Nutrient composition data (e.g., Protein (%), Fiber (%), Calcium (%), etc.)

**Note:** The nutrient matrix file is now mandatory. The optimizer will apply nutrient constraints from the requirements file, enabling full nutrient optimization.

## Optimization Logic

The API performs linear programming optimization to:
1. Minimize total cost
2. Meet nutrient requirements (nutrient matrix is mandatory)
3. Ensure the total mixture equals 100%

### Optimization Modes

- **Full Optimization**: Both cost and nutrient constraints are applied (default mode)
- **Partial Optimization**: When nutrient matrix is provided but no matching constraints are found

## Error Handling

- Comprehensive input validation
- Detailed error messages with debugging information
- Proper HTTP status codes
- Logging for debugging
- Special handling for infeasible solutions with detailed analysis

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

## Production Considerations

- API documentation is disabled in production
- CORS origins should be configured for security
- File uploads are processed in memory (consider size limits)
- Linear programming solver may have performance limits with large datasets
