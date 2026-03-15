# Findings

## 2026-03-12
- Installed extension path: `C:\Users\Administrator\.vscode\extensions\muhammad-ahmad.xlsx-viewer-1.7.4`
- Current installed package uses `markdown-it` plus GFM-related plugins.
- No `katex`, `mathjax`, `markdown-it-katex`, `markdown-it-texmath`, `remark-math`, or similar dependency appears in installed package metadata.
- README states Markdown support covers common GFM syntax and does not mention math rendering.
- Upstream source repo is available and keeps Markdown rendering in `src/webviews/md/mdWebview.ts`.
- The webview provider in `src/mdEditorProvider.ts` already whitelists `resources/` and `dist/`, so KaTeX assets can be served locally from `resources/vendor/katex/`.
- `markdown-it-texmath` exposes `math_inline`, `math_inline_double`, `math_block`, and `math_block_eqno` renderer hooks, which makes it possible to preserve original TeX source in `data-*` attributes while rendering KaTeX HTML.
- Preview-edit save path uses `turndown`, so math support must include custom reverse-conversion rules to avoid saving raw KaTeX HTML.
- Production bundle contains the new `md-math-inline` / `md-math-block` renderers and the extension bundle contains both `font-src` CSP allowance and a `katex.min.css` link.
- Packaged VSIX includes `resources/vendor/katex/` with local KaTeX CSS and fonts, so math rendering works offline inside the webview.
- Markdown settings are sent from `src/mdEditorProvider.ts` via `initSettings` / `settingsUpdated`, so adding a persisted `xlsxViewer.md.*` setting is straightforward.
- The webview-side `currentSettings` object in `src/webviews/md/mdWebview.ts` is the right place to carry a math size multiplier into DOM/CSS state.
- `src/webviews/shared/settingsManager.ts` currently renders only checkbox controls, so a slider or numeric input requires extending that component or bypassing it with one-off UI.
- Math styling currently lives only in `resources/md/mdWebview.css`, which makes a CSS variable based scale control low-risk.
- A shared settings-panel extension was enough: `SettingsManager` now supports range inputs without breaking the existing checkbox-only consumers.
- The new setting key is `xlsxViewer.md.mathScale`, clamped to `0.8`-`2.0` and surfaced both in VS Code settings and the Markdown panel slider.
- Applying the scale through `--md-math-scale` changes only formula rendering (`.md-math-inline`, `.md-math-display`, equation numbers) and leaves body text untouched.
