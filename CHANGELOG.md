# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-11

### Changed

- Every template now follows n8n's template guidelines: a yellow overview note in the top-left corner with "How it works", "Setup" and "Customization" (100-300 words, including limits), white section notes over each group of nodes, and descriptive node names (for example **Receive lead** instead of **Webhook**).
- The validator enforces these note rules (overview headings and length, every node inside a section note, no overlapping sections, short section notes).

### Fixed

- Templates import cleanly on both supported n8n lines, n8n 3 (Docker, n8n Cloud) and n8n 2 (npm, maintenance). Validation now checks every node against both lines and requires the newest version they share. The Webhook nodes in the lead enrichment, support reply and meeting notes templates move from 2.3 (n8n 3 only) to 2.2.

## [0.1.0] - 2026-12-10

### Added

- Eight templates: AI email triage, AI invoice extraction, lead enrichment (France), BODACC watch, public tender watch (BOAMP), weekly news digest, support reply drafts, meeting notes to actions.
- AI answers are validated by n8n's Structured Output Parser with a JSON Schema per step.
- Generator, validator against the latest n8n node definitions (fails on outdated node versions or invalid schemas), and Code-node tests.
- CI on every push and pull request, plus a weekly run against the newest n8n release.

[Unreleased]: https://github.com/SDK-E/n8n-ai-templates/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/SDK-E/n8n-ai-templates/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/SDK-E/n8n-ai-templates/releases/tag/v0.1.0
