# Spec Delta

## ADDED Requirements

### Requirement: 2D adventure blueprints progressively combine text and visual evidence
The system SHALL use user-requested Qwen3 generation from analyzed text to create the initial 2D adventure blueprint. A separate user-requested image/map analysis SHALL add visual evidence to a later blueprint assembly when a text blueprint exists. The system SHALL preserve source-stage results and provenance, and SHALL replace text-derived details only when overlapping visual evidence supports the replacement. It SHALL retain text-only details and identify unresolved conflicts rather than silently discarding contradictory source-supported evidence. Image-analysis results SHALL remain independently available when no text-derived blueprint exists.

#### Scenario: Generating the initial text blueprint
- **WHEN** a user requests a blueprint from text with usable Llama analysis results
- **THEN** the system creates a 2D blueprint whose generated layout is attributed to the configured Qwen3 model and whose observations retain their text-source provenance

#### Scenario: Enriching a text blueprint with map evidence
- **WHEN** a user requests image/map analysis after a text-derived blueprint exists
- **THEN** the system adds visual observations to a new blueprint revision, replaces only overlapping inferred details supported by visual evidence, and preserves text-only observations

#### Scenario: Contradictory source-supported evidence
- **WHEN** image/map evidence contradicts a source-supported text observation
- **THEN** the system retains provenance for both observations and exposes the conflict for review instead of silently overwriting either source

#### Scenario: Image analysis without a text blueprint
- **WHEN** image/map analysis completes before a text-derived blueprint exists
- **THEN** the system retains the visual results as independent evidence and does not report that a text blueprint was enriched
