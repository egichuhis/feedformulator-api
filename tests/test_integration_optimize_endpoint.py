import os
import importlib.util
import sys
import asyncio

# Load project and ensure imports work
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from app.api.optimization import optimize_feed

TESTFILES_DIR = os.path.join(os.path.dirname(__file__), '..', 'app', 'testfiles')


class _SimpleUpload:
    def __init__(self, fileobj, filename):
        self.file = fileobj
        self.filename = filename


def _make_upload_file(path, filename):
    f = open(path, 'rb')
    return _SimpleUpload(f, filename)


def test_optimize_endpoint_least_cost():
    ingr = _make_upload_file(os.path.join(TESTFILES_DIR, 'Ingredients.xlsx'), 'Ingredients.xlsx')
    req = _make_upload_file(os.path.join(TESTFILES_DIR, 'Requirements.xlsx'), 'Requirements.xlsx')
    nm = _make_upload_file(os.path.join(TESTFILES_DIR, 'NutrientMatrix.xlsx'), 'NutrientMatrix.xlsx')

    # Call the async endpoint directly
    # Allow fallback so an infeasible least_cost will try balanced/nutrient_max
    resp = asyncio.run(optimize_feed(ingr, req, nm, strategy='least_cost', budget_limit=None, allow_fallback=True))
    # optimize_feed returns a JSONResponse on success
    assert hasattr(resp, 'status_code')
    assert resp.status_code == 200
    body = resp.body
    # body is bytes; decode and parse as JSON
    import json
    parsed = json.loads(body)
    assert parsed['status'] == 'success'
    assert parsed['strategy'] in ('least_cost', 'balanced', 'nutrient_max')
    if parsed['strategy'] == 'balanced':
        assert 'nutrient_score' in parsed
    assert parsed['ingredients_used'] > 0
    assert 'constraint_summary' in parsed
    assert isinstance(parsed['constraint_summary']['total_constraints'], int)

