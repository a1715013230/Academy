# Task Plan

## Goal
Add configurable Markdown math font sizing to the forked `XLSX, CSV, TSV & Markdown Editor` VS Code extension, extending the existing math-rendering support with persistent VS Code settings and an in-panel control.

## Phases
| Status | Phase | Notes |
|---|---|---|
| completed | Prior math-rendering support | Base KaTeX rendering is already integrated and packaged in the fork |
| completed | Settings pipeline analysis | Provider already syncs Markdown settings, but settings panel currently only supports checkbox controls |
| completed | Configurable math sizing implementation | Added config schema, provider/webview sync, CSS variable application, and in-panel range control |
| completed | Validation and repackaging | `npm run check-types`, `npm run package`, and `npx @vscode/vsce package` all passed |

## Constraints
- Prefer editing source repo over patching installed bundled files.
- Keep Markdown behavior compatible with current GFM rendering.
- Avoid destructive changes to the user's installed environment until validation is clear.
- Keep the math size feature persistent across VS Code restarts.
- Preserve existing settings panel behavior for CSV/TSV/XLSX and other Markdown toggles.

## Errors Encountered
| Error | Attempt | Resolution |
|---|---|---|
