import pytest

import greeting
from greeting import greet_person


def test_greet_person_by_name():
    assert greet_person("Ada Lovelace") == "Hello, Ada Lovelace!"


def test_greet_person_trims_surrounding_whitespace():
    assert greet_person("  Ada Lovelace  ") == "Hello, Ada Lovelace!"


def test_greet_person_preserves_internal_spaces():
    assert greet_person("Ada  Lovelace") == "Hello, Ada  Lovelace!"


@pytest.mark.parametrize("name", ["", "   \t"])
def test_greet_person_rejects_blank_name(name):
    with pytest.raises(ValueError, match="^name must not be blank$"):
        greet_person(name)


def test_greet_people_returns_greetings_in_order_without_mutating_input():
    names = ["Ada Lovelace", "Grace Hopper"]

    result = greeting.greet_people(names)

    assert result == ["Hello, Ada Lovelace!", "Hello, Grace Hopper!"]
    assert result is not names
    assert names == ["Ada Lovelace", "Grace Hopper"]


def test_greet_people_normalizes_names_and_retains_duplicates_and_internal_spaces():
    names = ["  Ada  Lovelace  ", "Grace Hopper", "Ada  Lovelace"]

    result = greeting.greet_people(names)

    assert result == [
        "Hello, Ada  Lovelace!",
        "Hello, Grace Hopper!",
        "Hello, Ada  Lovelace!",
    ]
    assert names == ["  Ada  Lovelace  ", "Grace Hopper", "Ada  Lovelace"]


def test_greet_people_returns_a_fresh_empty_list():
    names = []

    result = greeting.greet_people(names)
    another_result = greeting.greet_people(names)

    assert result == []
    assert result is not names
    assert another_result == []
    assert another_result is not result
    assert names == []


@pytest.mark.parametrize("blank_name", ["", " \t"])
@pytest.mark.parametrize("position", [0, 1, 2])
def test_greet_people_rejects_blank_names_without_mutating_input(blank_name, position):
    names = ["  Ada Lovelace  ", "Grace Hopper"]
    names.insert(position, blank_name)
    original_names = names.copy()

    with pytest.raises(ValueError, match="^name must not be blank$"):
        greeting.greet_people(names)

    assert names == original_names
