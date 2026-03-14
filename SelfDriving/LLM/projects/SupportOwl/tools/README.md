# Tools Design

Primary tool set:

1. `doc_search(query, library, version)`
2. `version_lookup(library, version)`
3. `changelog_lookup(library, version, symbol)`
4. `snippet_exec(code, expected_behavior)`
5. `escalate(reason, evidence)`

Fallback evidence path:

6. `issue_lookup(query, library, version)` only when docs and changelog are insufficient

Design rules:

- Keep arguments minimal and strongly typed.
- Prefer official docs and changelog over community discussion.
- `snippet_exec` only supports minimal snippets and lightweight assertions.
- Log every tool call for trace grading, replay, and retry analysis.
