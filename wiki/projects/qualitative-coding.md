---
type: Index
title: Qualitative Coding Analysis Project Composition
description: Routing index compiled from the canonical Qualitative Coding Analysis project-membership manifest.
updated: 2026-09-09
source_revision: 3b8b6e5e0dc60f2d4f4f6702890882b6ec5f88d0
---

# Qualitative Coding Analysis project composition

Canonical source: [`docs/project-membership.yaml`](../../docs/project-membership.yaml).
This page reproduces only fields declared in that manifest. If this page and
the manifest disagree, the manifest governs.

## Declared members

| Repository ID | Role | Function | Workspace | Authority entrypoints | Contract seams |
| --- | --- | --- | --- | --- | --- |
| `qualitative_coding` | `primary` | Not declared | `default` | `CLAUDE.md`; `docs/VISION_AND_ARCHITECTURE.md`; `docs/CURRENT_STATE_AND_ROADMAP.md`; `docs/METHODS_AND_THEORY.md` | None declared |
| `llm_client` | `supporting` | Not declared | `on_claim` | `CLAUDE.md`; `README.md` | `python-package:llm_client` |
| `theory-forge` | `supporting` | Not declared | `on_claim` | `CLAUDE.md`; `README.md` | `theory-entman-adapter` |

## How to use this route

Resolve a repository by its exact `repository_id`, then open one of the
manifest-declared authority entrypoints shown above. This page does not infer
responsibility beyond the declared role, function, workspace, entrypoints, and
contract seams.
