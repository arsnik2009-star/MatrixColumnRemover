from pathlib import Path
import shutil

import pytest

from bank5.expert_system import RULES_PATH, add_rule, assess, load_rules


def test_rejects_below_income_boundary():
    result, trace = assess(29999, 24, load_rules(RULES_PATH))
    assert (result, [rule["id"] for rule in trace]) == ("reject", ["R1", "R5", "R6"])


def test_review_at_both_sides_of_income_threshold():
    rules = load_rules(RULES_PATH)
    assert assess(30000, 12, rules)[0] == "review"
    assert assess(59999, 24, rules)[0] == "review"
    assert assess(60000, 11, rules)[0] == "review"


def test_approval_and_explanation_at_exact_boundaries():
    result, trace = assess(60000, 12, load_rules(RULES_PATH))
    assert result == "approve"
    assert [rule["id"] for rule in trace] == ["R3", "R5", "R7"]
    assert all(rule["explanation"] for rule in trace)


def test_rejects_invalid_facts():
    for income, months in [(-1, 12), (60000, -1), ("60000", 12), (60000, True)]:
        with pytest.raises(ValueError):
            assess(income, months, load_rules(RULES_PATH))


def test_new_rule_persists_and_duplicate_is_rejected(tmp_path: Path):
    path = tmp_path / "rules.json"
    shutil.copyfile(RULES_PATH, path)
    rule = {"id": "R9", "priority": 10, "when": [[["months", "==", 0]]],
            "set": ["decision", "reject"], "explanation": "Стаж отсутствует."}
    add_rule(path, rule)
    result, trace = assess(80000, 0, load_rules(path))
    assert result == "reject"
    assert trace[-1]["id"] == "R9"
    original = path.read_bytes()
    with pytest.raises(ValueError):
        add_rule(path, rule)
    with pytest.raises(ValueError):
        add_rule(path, {**rule, "id": "R10", "when": [[["months", "exec", 0]]]})
    assert path.read_bytes() == original
