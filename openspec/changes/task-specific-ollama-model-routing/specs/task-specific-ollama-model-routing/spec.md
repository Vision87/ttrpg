# Spec Delta

## Purpose

Assigns local AI operations to models suited to their input modality, reasoning
complexity, and bounded output contract while keeping inference local and
traceable.

## ADDED Requirements

### Requirement: Task-specific local model roles

The system SHALL use `qwen3:14b` for narrative metadata, locations, entities, evidence, relationships, observation analysis, scene drafts, and text-derived blueprint or layout analysis. It SHALL use `qwen2.5vl:7b` for PDF and map image analysis and `llama3.1:8b-instruct-q4_K_M` for procedural mesh proposals by default.

#### Scenario: Complex narrative analysis

- **WHEN** a journey runs narrative extraction, cross-reference relationship, evidence, or scene-draft analysis with the default local configuration
- **THEN** the request uses `qwen3:14b` and records that model in its result provenance

#### Scenario: Modality-specific analysis

- **WHEN** a journey analyzes a rendered PDF/map image or requests a procedural mesh proposal
- **THEN** the request uses the configured vision or asset model role rather than the narrative model role

### Requirement: Configurable model roles

The system SHALL allow operators to override each model role independently while preserving the task-to-role separation and rejecting empty or unavailable required model selections before analysis starts.

#### Scenario: Override one role

- **WHEN** an operator supplies a different local model for blueprint analysis
- **THEN** blueprint requests use that model without changing the narrative, vision, or asset model selections

#### Scenario: Required model is unavailable

- **WHEN** a configured model is not installed and model pulling is disabled
- **THEN** platform startup reports the missing model names and does not start the application with an incomplete model configuration

### Requirement: Provenance and local-only compatibility

The system SHALL preserve the actual model name in analysis results, drafts, errors, regeneration jobs, and accepted asset provenance, and SHALL continue to require acknowledged loopback-only local model services for enabled operations.

#### Scenario: Model failure provenance

- **WHEN** a configured model times out or returns invalid output
- **THEN** the stored failure identifies the selected provider and model without falling back silently to another model

#### Scenario: Local-only enforcement

- **WHEN** an operator enables a model role without the required local-only acknowledgment or with a non-loopback endpoint
- **THEN** that role remains disabled and no source content is sent

### Requirement: Resource-aware default startup

The default platform configuration SHALL include the selected text, vision, and asset models in its readiness check and SHALL retain background-job timeouts so larger text-model inference does not require a long-lived browser request.

#### Scenario: Default startup readiness

- **WHEN** the platform starts with the default configuration
- **THEN** it verifies or downloads every required model role before launching the Python service

#### Scenario: Slow complex inference

- **WHEN** `qwen3:14b` takes longer than one browser request to complete a complex analysis
- **THEN** the analysis remains represented by the existing background job and status flow, with timeout or failure reported explicitly
