import pytest
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd()))

from app.utils import file_parser


BASE = Path('app/testfiles')


def test_parse_ingredients_sample():
    ings, costs, meta = file_parser.IngredientsParser.parse_ingredients(str(BASE/'Ingredients.xlsx'))
    assert isinstance(ings, list)
    assert len(ings) >= 5
    assert 'Wheat Bran' in ings
    assert isinstance(costs, dict)
    assert costs.get('Wheat Bran') == pytest.approx(23.0)


def test_parse_requirements_sample():
    reqs = file_parser.RequirementsParser.parse_requirements(str(BASE/'Requirements.xlsx'))
    assert isinstance(reqs, list)
    # should include entries for Total Aflatoxin and Crude Protein
    nutrients = [r['nutrient'] for r in reqs]
    assert any('Total Aflatoxin' in n for n in nutrients)
    assert any('Crude Protein' in n or 'Protein' in n for n in nutrients)


def test_parse_nutrient_matrix_sample():
    nm_df, nm_cols = file_parser.NutrientMatrixParser.parse_nutrient_matrix(str(BASE/'NutrientMatrix.xlsx'))
    assert 'Ingredient' in nm_df.columns
    assert 'Protein (%)' in nm_cols or any('protein' in c.lower() for c in nm_cols)
