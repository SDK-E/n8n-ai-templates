# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-11

### Fixed

- Webhook nodes now use version 2.2, so the lead enrichment, support reply and meeting notes templates open cleanly in the current n8n release (2.50.9). Version 2.3 only exists in n8n-nodes-base 3.x, which is published ahead of the n8n app.
- Validation now checks against the node packages that ship with the latest released n8n app instead of the newest n8n-nodes-base on npm (`N8N_VERSION` selects another release).

## [0.1.0] - 2026-12-10

### Added

- Eight templates: AI email triage, AI invoice extraction, lead enrichment (France), BODACC watch, public tender watch (BOAMP), weekly news digest, support reply drafts, meeting notes to actions.
- AI answers are validated by n8n's Structured Output Parser with a JSON Schema per step.
- Generator, validator against the latest n8n node definitions (fails on outdated node versions or invalid schemas), and Code-node tests.
- CI on every push and pull request, plus a weekly run against the newest n8n release.

[Unreleased]: https://github.com/SDK-E/n8n-ai-templates/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/SDK-E/n8n-ai-templates/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/SDK-E/n8n-ai-templates/releases/tag/v0.1.0
