from app.api import strategies


def test_build_strategy_info_contains_valid_entries():
    data = strategies._build_strategy_info()
    # Should include at least the 3 known strategies
    ids = [d['id'] for d in data]
    assert 'least_cost' in ids
    assert 'balanced' in ids
    assert 'nutrient_max' in ids
    # Each entry should include parameters and examples keys
    for d in data:
        assert 'parameters' in d
        assert isinstance(d['parameters'], list)
        assert 'examples' in d