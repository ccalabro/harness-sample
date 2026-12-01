# Personalized Greetings

## Purpose

Personalized greetings make the starter application respond to a person's name. This capability defines a small, testable input and output contract.

## Requirements

### Requirement: Greet a person by name

The application SHALL return `Hello, <name>!` for a nonblank name after trimming leading and trailing whitespace. It SHALL preserve the name's capitalization and internal spaces.

#### Scenario: Greet a named person

- **WHEN** a caller provides `Ada Lovelace`
- **THEN** the application returns `Hello, Ada Lovelace!`

#### Scenario: Trim surrounding whitespace

- **WHEN** a caller provides `  Ada Lovelace  `
- **THEN** the application returns `Hello, Ada Lovelace!`

### Requirement: Reject blank names

The application SHALL raise `ValueError` with the message `name must not be blank` when the supplied name is empty or contains only whitespace.

#### Scenario: Reject an empty name

- **WHEN** a caller provides an empty name
- **THEN** the application raises `ValueError` with the message `name must not be blank`

#### Scenario: Reject a whitespace-only name

- **WHEN** a caller provides a name containing only spaces or tabs
- **THEN** the application raises `ValueError` with the message `name must not be blank`

### Requirement: Greet multiple people in order

The application SHALL expose `greet_people(names: list[str]) -> list[str]`, returning one greeting per name in input order, including duplicate names. Each greeting SHALL use the individual greeting contract: trim surrounding whitespace, preserve capitalization and internal spaces, and return `Hello, <name>!`. The function SHALL leave the supplied list unchanged and return a new list. Existing `greet_person` behavior SHALL remain unchanged. Inputs outside a list of strings are outside this contract.

#### Scenario: Greet multiple people

- **WHEN** a caller provides `["Ada Lovelace", "Grace Hopper"]`
- **THEN** the result is `["Hello, Ada Lovelace!", "Hello, Grace Hopper!"]`
- **AND** the input list remains unchanged

#### Scenario: Normalize names and retain duplicates

- **WHEN** a caller provides `["  Ada  Lovelace  ", "Grace Hopper", "Ada  Lovelace"]`
- **THEN** the result is `["Hello, Ada  Lovelace!", "Hello, Grace Hopper!", "Hello, Ada  Lovelace!"]`
- **AND** the input list remains unchanged

#### Scenario: Greet nobody

- **WHEN** a caller provides an empty list
- **THEN** the result is a new empty list

### Requirement: Reject a batch containing a blank name

The application SHALL raise `ValueError` with the message `name must not be blank` if any name in a batch is empty or contains only whitespace. It SHALL return no partial result and SHALL leave the supplied list unchanged.

#### Scenario: Reject an empty name in a batch

- **WHEN** a caller provides `["Ada Lovelace", ""]`
- **THEN** the call raises `ValueError` with the message `name must not be blank`
- **AND** no partial result is returned and the input list remains unchanged

#### Scenario: Reject whitespace at the start of a batch

- **WHEN** a caller provides `[" \t", "Grace Hopper"]`
- **THEN** the call raises `ValueError` with the message `name must not be blank`
- **AND** no partial result is returned and the input list remains unchanged
