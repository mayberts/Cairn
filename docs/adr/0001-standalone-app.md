# 1. Cairn is a standalone app, not a Pantheon module

Date: 2026-11-30. Status: accepted.

## Context

The owner already runs Pantheon, a cross-platform achievement aggregator (FastAPI, APScheduler, Postgres, vanilla JS) deployed with Compose Manager on Unraid. Cairn overlaps with it on platform achievement sync. The options were a Pantheon module, a standalone app sharing Pantheon's stack, or a fully independent app.

## Decision

Cairn is a fully independent app in its own repository. It does not depend on or call Pantheon, and is free to choose its own stack.

The stack chosen is FastAPI, SQLite and vanilla JS with bundled Leaflet: one container, no database service, and familiar to the owner from Pantheon.

## Consequences

- Platform sync (Steam first) is built again in Cairn instead of being reused from Pantheon.
- SQLite fits a single-user, self-hosted app. Moving to Postgres would only affect `cairn/progress.py`.
- Game data lives in packs (YAML in git), separate from the code, so packs can be reviewed and changed without touching it.
