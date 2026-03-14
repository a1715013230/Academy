# 最终优化版 Prompt（基于参考图风格）

## 图 1：前向网络架构图（Forward Network）

```
Create a dense, publication-ready 2D scientific schematic in the style of a Nature Communications or Advanced Functional Materials figure. Use strict rectilinear layout grammar, compact annotations, flat vector rendering with pastel section backgrounds. The figure must be a unified composition with tightly packed modules, thin dark outlines, crisp borders, and directional arrows. Minimize gradients, avoid decorative shadows. Overall feel: scientific workflow schematic, not stylized architecture poster.

Single integrated rectangular canvas with clear outer boundary and internal panel dividers. Arrange as five connected labeled sections: (a), (b), (c), (d), (e), aligned horizontally. Dense, structured, highly organized.

Section (a) "Material Encoding" (pale yellow bg #FFFACD):
- Top: 15×15×2 dual-layer material grid as flat engineering schematic over faint grid background
- Layer 0: blue horizontal marks (→) for 0° LCE
- Layer 1: red vertical marks (↑) for 90° LCE
- Gray regions: passive material
- Include one small inset patch preview (3×3) with compact callout
- Bottom: three tiny embedded feature-map previews (16×16 each) as compact scientific channel thumbnails:
  * is_LCE (yellow gradient)
  * orient_cos (blue-red gradient)
  * orient_sin (green-purple gradient)
- Small legend for three material types
- Narrow connector module to next panel labeled "Encoder Transform"
- Label: "Material Grid (15×15×2)" and "Encoded Input (3×16×16)"

Section (b) "Encoder" (blue gradient bg #4682B4 to #1E3A5F):
- U-Net encoder as compact rectilinear block groups (not oversized rounded modules)
- 4 levels stacked vertically, decreasing size:
  * 16×16×32 (lightest blue, tallest block)
  * 8×8×64 (medium blue)
  * 4×4×128 (darker blue)
  * 2×2×256 (darkest blue, shortest)
- Multiple stacked sub-blocks at each level (suggest residual/conv structure)
- Connect with thin downward arrows labeled "MaxPool 2×2"
- White text inside each block: resolution + channels
- Dense, technical, publication-like

Section (c) "Bottleneck" (dark gray bg #2C3E50):
- Small dark rectilinear block "2×2×256"
- Label "Latent Features" below
- This is the narrowest part of U-shape

Section (d) "Decoder" (orange gradient bg #FF8C00 to #D35400):
- U-Net decoder as compact rectilinear block groups
- 4 levels stacked vertically, increasing size:
  * 4×4×128 (darkest orange, shortest)
  * 8×8×64 (medium orange)
  * 16×16×32 (lighter orange)
  * 16×16×2 (lightest orange, tallest)
- Multiple stacked sub-blocks at each level
- Connect with thin upward arrows labeled "ConvT 2×2"
- Add neat thin curved dashed gray arrows (#95A5A6) from encoder to decoder at matching levels:
  * 16×16 encoder → 16×16 decoder (outermost arc)
  * 8×8 encoder → 8×8 decoder (middle arc)
  * 4×4 encoder → 4×4 decoder (innermost arc)
- Label each skip connection "concat" in small gray text
- Dense, tightly packed

Section (e) "Output" (pale pink bg #FFE4E1):
- Top: 3 compact 16×16 displacement-field thumbnails as scientific result panels:
  * uₓ (blue-red colormap)
  * uᵧ (green-purple colormap)
  * uᵤ (yellow-blue colormap)
- Bottom: small 3D deformed rectangular surface mesh colored by z-displacement (blue to red)
  * Visible grid lines
  * One edge marked "Fixed" (thick black line)
  * Opposite edge marked "Free" (dashed line)
- Label: "Predicted Displacement (16×16×3)"

Add panel labels (a), (b), (c), (d), (e) in top-left corners (Arial Bold 10pt). Use Arial 8-10pt for labels, 6-8pt for annotations. Thin dark outlines (#2C3E50), crisp borders, consistent line weight (0.5pt), compact spacing. Aspect ratio 5:1.

Emphasize publication-style density: strong panel borders, tight packing, multiple inset modules, short labels, many arrows, interconnected subfigures. The figure should resemble a complex paper schematic assembled in Illustrator for a research article.

Avoid: glossy gradients, soft floating UI cards, poster-style minimalism, large decorative rounded blocks, excessive shadows, cinematic depth, conceptual AI-art aesthetics, empty white margins, simplified classroom U-Net diagrams, big decorative heatmaps, unrelated icons, database symbols, tables, screenshots, messy illegible text.
```

---

## 图 2：逆向优化框架图（Inverse Optimization Framework）

```
Create a dense, publication-ready 2D scientific schematic in the style of a Nature Communications or Science Advances figure. Use strict rectilinear layout grammar, compact annotations, flat vector rendering with pastel section backgrounds. The figure must be a unified composition with tightly packed modules, thin dark outlines, crisp borders, and directional arrows. Minimize gradients, avoid decorative shadows. Overall feel: scientific workflow schematic, not stylized poster.

Single integrated rectangular canvas with clear outer boundary and internal panel dividers. Arrange as five connected labeled sections: (a), (b), (c), (d), (e), aligned horizontally. Dense, structured, highly organized.

Section (a) "Target Input" (pale red bg #FFE4E1):
- Top: 3D colored surface mesh as scientific simulation inset
  * Blue-to-red colormap for z-displacement
  * Visible grid lines
  * Small labels for fixed/free boundaries
- Bottom: 3 tiny 16×16 displacement-field thumbnails as compact scientific channel thumbnails:
  * abs_x (blue-red gradient)
  * abs_y (green-purple gradient)
  * abs_z (yellow-blue gradient)
- Label: "Target Shape" and "u_target ∈ ℝ³ˣ¹⁶ˣ¹⁶"
- Small annotation: "FEM simulation or experimental data"

Section (b) "Inverse Ensemble" (pale green bg #E8F8F5):
- Top: 5 small stacked rectilinear blocks (vertical arrangement) labeled "Diffusion Model 1", "Model 2", ..., "Model 5"
- From each model, draw multiple thin lines (representing MC sampling) converging to circular fusion node
- Fusion node labeled "Conservative Fusion"
- From fusion node, output two elements:
  * 15×15 binary material grid (black/white checkerboard pattern) labeled "Anchor"
  * 15×15 heatmap (blue-to-red gradient) labeled "Tolerance Map"
- Compact callout boxes: "N models × 50 samples each", "t_low = 0.35, t_high = 0.65"
- Label: "Inverse Ensemble + Uncertainty"
- Dense, tightly packed, nested compartments

Section (c) "Forward Screening" (pale blue bg #EBF5FB):
- Top: 5 tiny 15×15 material grids (K candidates)
- Middle: 2 small parallel rectilinear blocks:
  * "Forward XY Model" (blue tint #4682B4)
  * "Forward Z Model" (orange tint #FF8C00)
- Arrows from both models converge to circular node labeled "err_xyz = w_xy·||Δxy|| + w_z·||Δz||"
- Bottom: horizontal bar chart with 5-6 bars, top 3 highlighted in green
- Label: "Candidate Screening (Top-K Selection)"
- Compact annotation: "K candidates → Rank by 3D error → Select Top-5"

Section (d) "Multi-Strategy Optimization" (pale purple bg #F4ECF7):
- 3 stacked rectilinear blocks (vertical arrangement):

  Box 1 (top, blue tint #4682B4):
  - Label: "Gradient Descent (80 steps)"
  - Inside: small curve transitioning from continuous (smooth line) to discrete (step function)
  - Formula: "L = L_data + λ_trust·L_trust + λ_tv·L_tv"

  Box 2 (middle, green tint #27AE60):
  - Label: "Discrete Greedy (60 steps)"
  - Inside: tiny 15×15 grid with 2-3 pixels highlighted in red (representing flips)
  - Annotation: "Prioritize high-uncertainty regions"

  Box 3 (bottom, purple tint #8E44AD):
  - Label: "Genetic Algorithm (optional, 400 gen)"
  - Inside: small simplified evolution cycle with arrows: Selection → Crossover → Mutation → Evaluation
  - Annotation: "Population = 60, Tournament selection"

- Connect the 3 boxes with thin downward arrows
- From Section (b)'s "Tolerance Map", draw thin dashed arrow pointing to Box 1 and Box 2, labeled "Uncertainty-guided"
- Label: "Multi-Strategy Optimization"
- Dense, technical, nested substructures

Section (e) "Final Validation" (pale yellow bg #FFFACD):
- Top: 5-column comparison grid with clear vertical dividers:
  * Column 1: Target shape (3D mesh, blue colormap)
  * Column 2: Initial material (15×15 grid from Section b)
  * Column 3: Optimized material (15×15 grid with red highlights showing changes)
  * Column 4: Predicted shape (3D mesh, orange colormap)
  * Column 5: Error map (heatmap, green=low error, red=high error)
- Bottom: small embedded table with performance metrics:
  | Metric | Value |
  |--------|-------|
  | RMSE   | 0.15 mm |
  | R²     | 0.998 |
  | Time   | 120 s |
- Label: "Final Result & Validation"
- Compact, integrated result panels

Add section labels (a), (b), (c), (d), (e) in top-left corners (Arial Bold 10pt). Draw thick arrows between sections showing data flow, annotate with tensor shapes (e.g., "(2×15×15)", "(3×16×16)"). Use Arial 8-10pt for labels, 6-8pt for annotations. Thin dark outlines (#2C3E50), crisp borders, consistent line weight (0.5pt), compact spacing. Aspect ratio 6:1.

Emphasize publication-style density: strong panel borders, tight packing, multiple inset modules, short labels, many arrows, interconnected subfigures. The figure should resemble a complex paper schematic assembled in Illustrator for a research article.

Avoid: glossy gradients, soft floating UI cards, poster-style minimalism, large decorative rounded blocks, excessive shadows, cinematic depth, conceptual AI-art aesthetics, empty white margins, simplified diagrams, big decorative heatmaps, unrelated icons, database symbols, tables, screenshots, messy illegible text.
```

---

## Midjourney 使用（推荐）

### 图 1
```
/imagine prompt: [复制上面图 1 的完整 prompt] --ar 5:1 --style raw --v 6 --quality 2
```

### 图 2
```
/imagine prompt: [复制上面图 2 的完整 prompt] --ar 6:1 --style raw --v 6 --quality 2
```

**参数说明**：
- `--ar 5:1` / `--ar 6:1`：宽高比（横向布局）
- `--style raw`：减少艺术化处理，更接近技术图
- `--v 6`：使用 Midjourney v6 模型
- `--quality 2`：最高质量（消耗 2 倍 GPU 时间）

---

## DALL-E 3 使用（ChatGPT Plus）

直接粘贴 prompt，追加：
```
Generate in high resolution (4K), suitable for academic publication printing. Use flat vector style, not photorealistic rendering.
```

---

## Stable Diffusion 使用

### 图 1 设置
- Width: 1920, Height: 384
- Steps: 50
- CFG Scale: 7
- Sampler: DPM++ 2M Karras
- Negative prompt:
  ```
  blurry, low quality, cartoon, anime, 3D render, photorealistic, glossy,
  floating cards, poster style, decorative, excessive shadows, cinematic,
  AI art, empty margins, simplified diagram, big heatmaps, icons, database,
  tables, screenshots, messy text, watermark, signature
  ```

### 图 2 设置
- Width: 2304, Height: 384
- 其他参数同上

---

## 快速修复指令

### 如果图 1 的跳跃连接不清晰
```
Regenerate with more emphasis on skip connections. Draw them as neat thin curved dashed gray arrows with different arc heights (outermost highest, innermost lowest) to avoid overlap. Each arrow should be clearly labeled "concat" in small gray text. Make the arcs smooth and professional.
```

### 如果图 1 的材料网格箭头太小
```
Regenerate with larger and bolder orientation arrows in the material grid. Blue squares should have clear horizontal arrows (→) at 50% of square size. Red squares should have clear vertical arrows (↑) at 50% of square size. Make arrows thick and visible.
```

### 如果图 2 的优化模块不清晰
```
Regenerate with more emphasis on the 3 sequential optimization boxes in Section (d). Make them clearly stacked vertically with distinct background colors (blue, green, purple). Show internal details clearly: gradient curve in Box 1, grid with red flips in Box 2, evolution cycle in Box 3. Add clear labels and formulas.
```

### 如果图 2 的 Tolerance Map 连接不明显
```
Regenerate with a clear thin dashed arrow from Section (b)'s Tolerance Map pointing to Section (d)'s Gradient and Discrete boxes. Label the arrow "Uncertainty-guided" in purple text. Make the arrow path clear and avoid overlap with other elements.
```

### 如果整体布局太挤或太松
```
Regenerate with adjusted spacing. [Choose one:]
- More compact: Reduce spacing between sections to 0.3 cm, make modules smaller
- More spacious: Increase spacing between sections to 0.8 cm, make modules larger
Keep the overall aspect ratio the same.
```

---

## 颜色代码速查（用于后期微调）

| 元素 | Hex Code | 用途 |
|------|----------|------|
| 淡黄色背景 | #FFFACD | 材料编码、最终验证 |
| 淡红色背景 | #FFE4E1 | 目标输入、输出 |
| 淡绿色背景 | #E8F8F5 | 逆向集成 |
| 淡蓝色背景 | #EBF5FB | 前向筛选 |
| 淡紫色背景 | #F4ECF7 | 优化 |
| 编码器蓝色 | #4682B4 | Encoder 模块 |
| 解码器橙色 | #FF8C00 | Decoder 模块 |
| 瓶颈深色 | #2C3E50 | Bottleneck |
| 跳跃连接灰色 | #95A5A6 | Skip connection |
| 0° LCE 蓝色 | #6495ED | Layer 0 箭头 |
| 90° LCE 红色 | #DC6464 | Layer 1 箭头 |

---

## 最终检查清单

### 图 1
- [ ] 5 个 section 清晰可见，有明确的边界
- [ ] 材料网格显示双层结构（蓝色 → + 红色 ↑）
- [ ] U-Net 编码器-解码器对称（4 层）
- [ ] 跳跃连接用虚线弧形箭头表示（3 条）
- [ ] 输出显示 3 个位移场 + 3D 曲面
- [ ] Section 标签 (a)-(e) 清晰
- [ ] 所有张量尺寸标注正确

### 图 2
- [ ] 5 个 section 清晰可见，有明确的边界
- [ ] Inverse Ensemble 显示 5 个模型 + 融合节点
- [ ] Forward Screening 显示双模型 + 柱状图
- [ ] Multi-Strategy 显示 3 个串联模块
- [ ] Tolerance Map 箭头指向优化模块
- [ ] 最终验证显示 5 列对比图
- [ ] Section 标签 (a)-(e) 清晰
- [ ] 性能指标表格清晰

---

**文件位置**：`d:/Academy/shcolar/3D_LCE_plate/function/MINIMAL_PROMPTS.md`
**最后更新**：2026-02-27
**风格参考**：Nature Communications / Advanced Functional Materials
