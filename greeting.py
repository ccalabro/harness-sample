def greet_person(name: str) -> str:
    """Return a greeting for a nonblank person's name."""
    normalized_name = name.strip()
    if not normalized_name:
        raise ValueError("name must not be blank")
    return f"Hello, {normalized_name}!"


def greet_people(names: list[str]) -> list[str]:
    """Return ordered greetings, raising on any blank name without changing input."""
    return [greet_person(name) for name in names]
