# Proposal

## Why

The sample currently greets one person at a time. Batch greetings provide a small feature for exercising the Feature lane, while updated documentation helps contributors choose among the three development lanes.

## What Changes

- Add `greet_people(names: list[str]) -> list[str]` alongside `greet_person`.
- Return greetings in input order, retaining duplicates and applying the existing name normalization and blank-name error to each entry.
- Return an empty list for an empty input; raise on any blank name without returning a partial result.
- Update README with an overview of Feature, Fix, and Small Change, each lane's steps and approval requirements, and examples of when to choose each.
- Update existing README workflow and setup wording to match the lane-specific requirements and add a batch greeting usage example.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `personalized-greetings`: Add ordered batch greetings using the existing individual greeting contract.

## Impact

Changes affect `greeting.py`, greeting tests, and README. The public Python API gains one function with no new dependencies. The existing individual greeting behavior remains compatible. The README describes the existing lane machinery; this change does not modify it. No commits or publication are authorized.
