# Spec Delta

## ADDED Requirements

### Requirement: PDF text analysis and blueprint generation are user-directed stages
The system SHALL save an uploaded PDF and its page-referenced extracted text, then automatically run the configured Llama text-analysis stage against available extracted text. Upload SHALL NOT automatically run image/map analysis, Qwen3 blueprint layout generation, or blueprint assembly. The system SHALL expose separate user actions for Qwen3 text-derived blueprint generation and image/map analysis, with status and model provenance for each stage. Image/map analysis SHALL remain available when text analysis fails or no text blueprint exists.

#### Scenario: Uploading a PDF
- **WHEN** a user uploads a valid PDF
- **THEN** the system saves the source and extracted text, runs Llama text analysis, and leaves image analysis and blueprint generation pending until requested

#### Scenario: Requesting text-derived blueprint generation
- **WHEN** a user requests generation from extracted text after text analysis has produced usable results
- **THEN** the system generates the initial 2D blueprint using the configured Qwen3 blueprint-layout model and reports its provenance separately from Llama text analysis

#### Scenario: Requesting image analysis without a text blueprint
- **WHEN** a user requests image/map analysis while text analysis is unavailable or no text blueprint has been generated
- **THEN** the system runs the configured image-analysis model and retains its results without claiming that a text-derived blueprint was enriched
