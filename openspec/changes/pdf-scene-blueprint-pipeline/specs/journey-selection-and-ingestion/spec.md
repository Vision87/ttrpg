# Spec Delta

## ADDED Requirements

### Requirement: PDF imports persist before staged analysis
The system SHALL durably save a valid uploaded PDF, including a scanned or mixed PDF with no extractable text on some or all pages, and an associated ruleset-scoped journey record before starting analysis. It SHALL expose the journey and analysis stage states while work is pending, running, complete or failed, and SHALL report failures without deleting the saved source or successful results. Existing upload limits, source deletion, text access and legacy imports SHALL remain supported.

#### Scenario: Model analysis fails after upload
- **WHEN** a valid PDF has been saved and a model stage fails
- **THEN** the journey and PDF remain available and the failed stage reports its error

#### Scenario: Service restarts during analysis
- **WHEN** analysis is interrupted by a service restart
- **THEN** completed stage results remain available and interrupted work is reported as retryable rather than complete

#### Scenario: OCR is unavailable
- **WHEN** a saved scanned PDF requires OCR but the local OCR engine is unavailable or fails
- **THEN** the source remains available, the text extraction stage reports a retryable failure and successful independent results are preserved

### Requirement: Analysis stages can be retried independently
The system SHALL allow a user to retry failed or interrupted PDF analysis stages using the retained source without discarding successful stages, existing accepted maps, entry points or links. It SHALL prevent concurrent conflicting work for the same journey and report stale or failed updates rather than overwriting reviewed data. A legacy journey without a retained PDF SHALL request the original PDF before analysis.

#### Scenario: Retrying one failed stage
- **WHEN** image analysis fails but text analysis succeeds and the user retries image analysis
- **THEN** the successful text result remains available and the retry updates only the affected stage and its dependent blueprint

#### Scenario: Retrying a legacy journey
- **WHEN** the user starts PDF analysis for a journey without a retained source
- **THEN** the system requests the original PDF instead of claiming analysis succeeded
