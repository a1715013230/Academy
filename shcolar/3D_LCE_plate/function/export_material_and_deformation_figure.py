#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
导出“材料分布 + 对应变形”的高质量论文图（论文风格简洁配色）

特点
----
- 直接从 NPZ 数据集读取材料与位移（优先使用 *_16x16 键，避免加载 61×61 大数组）
- 输出高清 PNG + 矢量 PDF
- 材料支持发散配色（0° vs 90°）并做边界平滑显示；位移用一致的色标范围
- 变形支持 3D 曲面：X+abs_x, Y+abs_y, Z=abs_z（更直观）

用法
----
修改 EXPORT_CONFIG 后运行：
    python function/export_material_and_deformation_figure.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.cm import ScalarMappable
import colorsys


EXPORT_CONFIG: Dict = {
    # -------------------- 数据 --------------------
    "dataset_npz_path": r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp3_materials_abs&corot.npz",
    "material_key_candidates": ["inBinary", "materials"],
    "abs_keys": {
        "x": ["disp_abs_x_16x16", "disp_abs_x"],
        "y": ["disp_abs_y_16x16", "disp_abs_y"],
        "z": ["disp_abs_z_16x16", "disp_abs_z"],
    },
    # 可选：如果你想同时输出 corot_z/rigid_z 面板，可以开启并提供候选键
    "extra_keys": {
        "corot_z": ["disp_corot_z_16x16", "disp_corot_z"],
    },
    "load_extra": False,

    # 样本选择：二选一
    "sample_index": 0,          # 直接指定 index（最可控）
    # "sample_index": None,     # 或者设 None + random_seed 随机挑
    "random_seed": 1221,

    # 物理尺寸（用于 3D 变形坐标）
    "physical_size_xy": (45.0, 45.0),

    # -------------------- 输出 --------------------
    "output_dir": r"E:\results\fig",
    "output_prefix": "paper_material_deformation",
    "dpi": 600,            # PNG 有效；SVG/PDF 为矢量，不依赖 dpi
    "save_png": False,
    "save_pdf": False,
    "save_svg": True,
    "save_interactive_html": True,   # 交互式 3D（浏览器内 360° 旋转）
    "plotly_cdn": "https://cdn.plot.ly/plotly-2.27.0.min.js",
    # PowerPoint 可旋转：导出 3D 模型（OBJ+MTL+PNG 纹理），PPT 里“插入->3D 模型”即可旋转
    "save_ppt_3d_model": True,
    "ppt_3d_format": "obj",          # 目前实现 obj
    "ppt_texture_size": 1024,        # 纹理分辨率，越大越清晰（文件也更大）
    # 拆分导出：每一层/通道单独一张图（无任何标注）
    "export_separate_layers": True,
    # 合成面板图（默认关闭；会包含标题/色条等文字）
    "export_combined_panel": False,

    # -------------------- 图形风格（Nature-like） --------------------
    "figsize": (11.2, 4.2),  # 横向两栏风格
    "font_family": "DejaVu Sans",
    "font_size": 10,
    "spine_linewidth": 0.8,
    "tick_width": 0.8,
    "tick_length": 3.0,

    # 材料离散配色（Nature 常用：干净、对比明确）
    # 0: none, 1: 0deg, 2: 90deg, 3: overlap
    # 低饱和度配色（偏 Nature 风格：柔和但可区分）
    "material_colors": {
        "none": "#E2E2E2",      # passive（非LCE）浅灰
        "deg0": "#6B8FB9",      # muted blue
        "deg90": "#D8A15A",     # muted orange
        "overlap": "#8A7BBE",   # muted purple
    },

    # 位移配色（连续）
    # 参考 run_demo_xyz.py：位移用 RdBu_r（红-白-蓝）+ 对称色标
    "disp_cmap": "RdBu_r",
    "disp_symmetric": True,        # vmin/vmax 对称
    "disp_percentile_clip": 99.5,  # 色标范围：按分位数裁剪，避免离群点拉爆
    "disp_vlim_mode": "per_component",  # "unified" | "per_component"
    "disp_interpolation": "bicubic",    # 边界更平滑（"nearest" | "bilinear" | "bicubic"）
    "cmap_desaturate": 0.0,        # 0~1：进一步降低饱和度（对 disp_cmap / surface_cmap 生效）

    # 3D 曲面配色
    "surface_cmap": "cividis",     # 相比 viridis 更低饱和、论文更稳
    "surface_alpha": 1.0,
    "surface_stride": 1,           # 16×16 不需要稀疏；如更大可设 2/3
    "surface_view": (25, -60),     # (elev, azim)
}


def _pick_existing_key(files: Sequence[str], candidates: Sequence[str]) -> str:
    files_set = set(files)
    for k in candidates:
        if k in files_set:
            return k
    raise KeyError(f"None of the keys exist in NPZ: {list(candidates)}")


def _normalize_materials_to_N2HW(materials_raw: np.ndarray) -> np.ndarray:
    """将材料统一成 (N, 2, 15, 15)。"""
    arr = np.asarray(materials_raw)
    if arr.ndim != 4:
        raise ValueError(f"材料数组维度异常: {arr.shape}")

    # 常见：MATLAB (H,W,2,N) -> (N,H,W,2)
    if arr.shape[-1] != 2:
        arr = np.transpose(arr, (3, 0, 1, 2))

    if arr.shape[-1] != 2:
        raise ValueError(f"无法识别材料数组: {arr.shape}")

    N, H, W, _ = arr.shape
    if (H, W) != (15, 15):
        raise ValueError(f"材料网格应为 15x15，实际 {(H, W)}")

    mats = np.transpose(arr, (0, 3, 1, 2)).astype(np.float32)  # (N,2,15,15)
    return mats


def _to_nhw(field: np.ndarray, n_samples: int) -> np.ndarray:
    """将位移字段统一成 (N,H,W)。"""
    arr = np.asarray(field)
    if arr.ndim == 4:
        arr = np.squeeze(arr)
    if arr.ndim != 3:
        raise ValueError(f"位移场维度异常: {arr.shape}")

    H0, W0 = int(arr.shape[0]), int(arr.shape[1])
    if (H0, W0) in [(61, 61), (16, 16)]:
        nhw = np.transpose(arr, (2, 0, 1))
    else:
        nhw = arr

    if int(nhw.shape[0]) != int(n_samples):
        raise ValueError(f"位移样本数不匹配: N_mat={n_samples}, N_disp={nhw.shape[0]}")
    return nhw.astype(np.float32)


def _downsample_stride_nhw(nhw: np.ndarray, out_h: int, out_w: int) -> np.ndarray:
    """固定步长抽样 (N,H,W)->(N,out_h,out_w)，与 61->16 一致。"""
    arr = np.asarray(nhw, dtype=np.float32)
    N, H, W = arr.shape
    if (H, W) == (out_h, out_w):
        return arr
    dy_num = H - 1
    dx_num = W - 1
    dy_den = out_h - 1
    dx_den = out_w - 1
    if (dy_num % dy_den) != 0 or (dx_num % dx_den) != 0:
        raise ValueError(f"stride downsample 不可整除: {(H, W)} -> {(out_h, out_w)}")
    sy = dy_num // dy_den
    sx = dx_num // dx_den
    iy = (np.arange(out_h, dtype=np.int64) * sy).clip(0, H - 1)
    ix = (np.arange(out_w, dtype=np.int64) * sx).clip(0, W - 1)
    out = arr[:, iy][:, :, ix]
    if out.shape != (N, out_h, out_w):
        raise RuntimeError(f"Unexpected downsampled shape: {out.shape}")
    return out.astype(np.float32)


def _material_to_categories(material_2hw: np.ndarray) -> np.ndarray:
    """
    material_2hw: (2,15,15) with layer0/layer1 binary-ish
    returns cat: (15,15) in {0,1,2,3} = none/0deg/90deg/overlap
    """
    m = np.asarray(material_2hw, dtype=np.float32)
    if m.shape != (2, 15, 15):
        raise ValueError(f"Expected (2,15,15), got {m.shape}")
    a = m[0] > 0.5
    b = m[1] > 0.5
    cat = np.zeros((15, 15), dtype=np.int64)
    cat[a & (~b)] = 1
    cat[(~a) & b] = 2
    cat[a & b] = 3
    return cat


def _compute_disp_vlim(fields: Sequence[np.ndarray], percentile_clip: float, symmetric: bool) -> Tuple[float, float]:
    vals = np.concatenate([np.asarray(f, dtype=np.float64).reshape(-1) for f in fields], axis=0)
    q = float(np.percentile(np.abs(vals), float(percentile_clip)))
    if not np.isfinite(q) or q <= 1e-12:
        q = float(np.max(np.abs(vals)) + 1e-6)
    if symmetric:
        return -q, q
    return float(np.percentile(vals, 100.0 - percentile_clip)), float(np.percentile(vals, percentile_clip))


def _compute_disp_vmax(field: np.ndarray, percentile_clip: float) -> float:
    v = np.asarray(field, dtype=np.float64).reshape(-1)
    q = float(np.percentile(np.abs(v), float(percentile_clip)))
    if not np.isfinite(q) or q <= 1e-12:
        q = float(np.max(np.abs(v)) + 1e-6)
    return float(q)


def _apply_nature_style(cfg: Dict) -> None:
    plt.rcParams.update({
        "font.family": cfg.get("font_family", "DejaVu Sans"),
        "font.size": float(cfg.get("font_size", 10)),
        "axes.linewidth": float(cfg.get("spine_linewidth", 0.8)),
        "xtick.major.width": float(cfg.get("tick_width", 0.8)),
        "ytick.major.width": float(cfg.get("tick_width", 0.8)),
        "xtick.major.size": float(cfg.get("tick_length", 3.0)),
        "ytick.major.size": float(cfg.get("tick_length", 3.0)),
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
    })


def _desaturate_cmap(cmap, amount: float = 0.55):
    """
    统一把任何 colormap 做“降饱和”处理（更接近 Nature 低饱和度风格）。
    amount: 0~1，越大越灰。
    """
    amount = float(np.clip(amount, 0.0, 1.0))
    if isinstance(cmap, str):
        base = plt.get_cmap(cmap)
    else:
        base = cmap
    xs = np.linspace(0.0, 1.0, 256)
    cols = base(xs)
    out = cols.copy()
    for i in range(cols.shape[0]):
        r, g, b, a = cols[i]
        h, l, s = colorsys.rgb_to_hls(float(r), float(g), float(b))
        s = s * (1.0 - amount)
        r2, g2, b2 = colorsys.hls_to_rgb(h, l, s)
        out[i, 0] = r2
        out[i, 1] = g2
        out[i, 2] = b2
        out[i, 3] = a
    return matplotlib.colors.LinearSegmentedColormap.from_list(f"{getattr(base, 'name', 'cmap')}_desat", out)


def _save_imshow_svg(
    out_path: Path,
    img: np.ndarray,
    cmap,
    norm=None,
    vmin=None,
    vmax=None,
    figsize: Tuple[float, float] = (2.2, 2.2),
    interpolation: str = "nearest",
) -> None:
    fig, ax = plt.subplots(figsize=figsize)
    ax.imshow(img, cmap=cmap, norm=norm, vmin=vmin, vmax=vmax, interpolation=interpolation)
    ax.set_axis_off()
    fig.savefig(out_path, format="svg", bbox_inches="tight", pad_inches=0.0, transparent=True)
    plt.close(fig)


def _save_surface_svg(
    out_path: Path,
    X: np.ndarray,
    Y: np.ndarray,
    Z: np.ndarray,
    cmap,
    clip_percentile: float = 99.5,
    view: Tuple[float, float] = (25, -60),
    alpha: float = 1.0,
    figsize: Tuple[float, float] = (4.4, 3.2),
) -> None:
    # 3D surface SVG：Matplotlib 会输出大量矢量 patch，文件可能较大，但符合“SVG”要求
    fig = plt.figure(figsize=figsize)
    ax = fig.add_subplot(111, projection="3d")

    z_abs = np.abs(Z.reshape(-1))
    z_q = float(np.percentile(z_abs, float(clip_percentile)))
    if not np.isfinite(z_q) or z_q <= 1e-12:
        z_q = float(np.max(z_abs) + 1e-6)
    znorm = plt.Normalize(vmin=-z_q, vmax=z_q)
    cmap_obj = plt.get_cmap(cmap) if isinstance(cmap, str) else cmap
    facecolors = cmap_obj(znorm(Z))

    ax.plot_surface(
        X,
        Y,
        Z,
        facecolors=facecolors,
        rstride=1,
        cstride=1,
        linewidth=0.0,
        antialiased=True,
        shade=False,
        alpha=float(alpha),
    )
    ax.view_init(elev=float(view[0]), azim=float(view[1]))
    ax.set_axis_off()
    ax.grid(False)
    try:
        ax.xaxis.pane.fill = False
        ax.yaxis.pane.fill = False
        ax.zaxis.pane.fill = False
    except Exception:
        pass

    fig.savefig(out_path, format="svg", bbox_inches="tight", pad_inches=0.0, transparent=True)
    plt.close(fig)


def _compute_vertex_normals_grid(X: np.ndarray, Y: np.ndarray, Z: np.ndarray) -> np.ndarray:
    """
    Approximate per-vertex normals on a regular grid.
    Returns normals shaped (H,W,3) float64.
    """
    X = np.asarray(X, dtype=np.float64)
    Y = np.asarray(Y, dtype=np.float64)
    Z = np.asarray(Z, dtype=np.float64)
    P = np.stack([X, Y, Z], axis=-1)  # (H,W,3)

    dPdu = np.zeros_like(P)
    dPdv = np.zeros_like(P)

    dPdu[:, 1:-1] = (P[:, 2:] - P[:, :-2]) * 0.5
    dPdu[:, 0] = P[:, 1] - P[:, 0]
    dPdu[:, -1] = P[:, -1] - P[:, -2]

    dPdv[1:-1, :] = (P[2:, :] - P[:-2, :]) * 0.5
    dPdv[0, :] = P[1, :] - P[0, :]
    dPdv[-1, :] = P[-1, :] - P[-2, :]

    n = np.cross(dPdu, dPdv)
    nn = np.linalg.norm(n, axis=-1, keepdims=True)
    nn = np.maximum(nn, 1e-12)
    return n / nn


def _save_surface_obj_with_texture(
    out_base: Path,
    X: np.ndarray,
    Y: np.ndarray,
    Z: np.ndarray,
    cmap,
    clip_percentile: float = 99.5,
    texture_size: int = 1024,
) -> None:
    """
    Export a textured OBJ for PowerPoint rotation.
    Outputs:
      - out_base.with_suffix('.obj')
      - out_base.with_suffix('.mtl')
      - out_base.with_name(out_base.name + '_texture.png')
    """
    out_base = Path(out_base)
    obj_path = out_base.with_suffix(".obj")
    mtl_path = out_base.with_suffix(".mtl")
    tex_path = out_base.with_name(out_base.name + "_texture.png")

    X = np.asarray(X, dtype=np.float64)
    Y = np.asarray(Y, dtype=np.float64)
    Z = np.asarray(Z, dtype=np.float64)
    H, W = Z.shape

    # colormap -> texture (based on Z)
    z_abs = np.abs(Z.reshape(-1))
    z_q = float(np.percentile(z_abs, float(clip_percentile)))
    if not np.isfinite(z_q) or z_q <= 1e-12:
        z_q = float(np.max(z_abs) + 1e-6)
    znorm = plt.Normalize(vmin=-z_q, vmax=z_q)
    cmap_obj = plt.get_cmap(cmap) if isinstance(cmap, str) else cmap
    rgba = cmap_obj(znorm(Z))  # (H,W,4)

    texture_size = int(max(64, texture_size))
    try:
        from PIL import Image  # type: ignore

        im = (np.clip(rgba, 0.0, 1.0) * 255.0).astype(np.uint8)
        img = Image.fromarray(im, mode="RGBA").resize((texture_size, texture_size), resample=Image.BICUBIC)
        img.save(tex_path)
    except Exception:
        plt.imsave(tex_path, rgba)

    # write MTL
    mtl_text = "\n".join([
        "newmtl surface0",
        "Ka 1.000 1.000 1.000",
        "Kd 1.000 1.000 1.000",
        "Ks 0.000 0.000 0.000",
        "d 1.000",
        "illum 1",
        f"map_Kd {tex_path.name}",
        "",
    ])
    mtl_path.write_text(mtl_text, encoding="utf-8")

    # normals + UVs
    nrm = _compute_vertex_normals_grid(X, Y, Z)  # (H,W,3)
    us = np.linspace(0.0, 1.0, W, dtype=np.float64)
    vs = np.linspace(0.0, 1.0, H, dtype=np.float64)
    U, V = np.meshgrid(us, vs, indexing="xy")
    V = 1.0 - V

    def vid(r: int, c: int) -> int:
        return r * W + c + 1

    lines: List[str] = []
    lines.append("# Exported for PowerPoint 3D rotation (OBJ+MTL+PNG)")
    lines.append(f"mtllib {mtl_path.name}")
    lines.append("o deformed_surface")

    for r in range(H):
        for c in range(W):
            lines.append(f"v {X[r, c]:.8f} {Y[r, c]:.8f} {Z[r, c]:.8f}")

    for r in range(H):
        for c in range(W):
            lines.append(f"vt {U[r, c]:.8f} {V[r, c]:.8f}")

    for r in range(H):
        for c in range(W):
            nx, ny, nz = nrm[r, c]
            lines.append(f"vn {nx:.8f} {ny:.8f} {nz:.8f}")

    lines.append("usemtl surface0")

    for r in range(H - 1):
        for c in range(W - 1):
            v00 = vid(r, c)
            v01 = vid(r, c + 1)
            v10 = vid(r + 1, c)
            v11 = vid(r + 1, c + 1)
            lines.append(f"f {v00}/{v00}/{v00} {v01}/{v01}/{v01} {v11}/{v11}/{v11}")
            lines.append(f"f {v00}/{v00}/{v00} {v11}/{v11}/{v11} {v10}/{v10}/{v10}")

    obj_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _mpl_cmap_to_plotly_colorscale(cmap, n: int = 64) -> List[List[object]]:
    """
    Convert a Matplotlib colormap to a Plotly colorscale.
    Returns list: [[t0, 'rgb(r,g,b)'], ...] where t in [0,1].
    """
    cmap_obj = plt.get_cmap(cmap) if isinstance(cmap, str) else cmap
    n = int(max(2, n))
    xs = np.linspace(0.0, 1.0, n)
    cols = cmap_obj(xs)
    out: List[List[object]] = []
    for t, (r, g, b, _a) in zip(xs.tolist(), cols.tolist()):
        out.append([float(t), f"rgb({int(round(r * 255))},{int(round(g * 255))},{int(round(b * 255))})"])
    return out


def _save_surface_html_plotly(
    out_path: Path,
    X: np.ndarray,
    Y: np.ndarray,
    Z: np.ndarray,
    colorscale,
    opacity: float = 1.0,
    plotly_cdn: str = "https://cdn.plot.ly/plotly-2.27.0.min.js",
) -> None:
    """
    保存交互式 3D（HTML）。打开后可鼠标 360° 旋转缩放。
    - 不显示坐标轴/网格/色条
    - 背景透明（适合叠到论文排版底色上）
    """
    Xl = np.asarray(X, dtype=float).tolist()
    Yl = np.asarray(Y, dtype=float).tolist()
    Zl = np.asarray(Z, dtype=float).tolist()

    if isinstance(colorscale, str):
        colorscale_js = json.dumps(colorscale)
    else:
        colorscale_js = json.dumps(colorscale, ensure_ascii=False)

    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>Deformed surface</title>
  <script src="{plotly_cdn}"></script>
  <style>
    html, body, #plot {{
      width: 100%;
      height: 100%;
      margin: 0;
      padding: 0;
      background: transparent;
    }}
  </style>
</head>
<body>
  <div id="plot"></div>
  <script>
      const data = [{{
        type: "surface",
        x: {json.dumps(Xl)},
        y: {json.dumps(Yl)},
        z: {json.dumps(Zl)},
        surfacecolor: {json.dumps(Zl)},
        colorscale: {colorscale_js},
        showscale: false,
        opacity: {float(opacity):.6f},
        hoverinfo: "skip"
      }}];
    const layout = {{
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      margin: {{l:0, r:0, b:0, t:0}},
      scene: {{
        xaxis: {{visible:false}},
        yaxis: {{visible:false}},
        zaxis: {{visible:false}},
        bgcolor: "rgba(0,0,0,0)",
        aspectmode: "data"
      }}
    }};
    const config = {{
      displayModeBar: false,
      responsive: true
    }};
    Plotly.newPlot("plot", data, layout, config);
  </script>
</body>
</html>
"""
    out_path.write_text(html, encoding="utf-8")


def export_one(cfg: Dict) -> Path:
    cfg = dict(cfg)
    _apply_nature_style(cfg)

    ds_path = Path(cfg["dataset_npz_path"])
    if not ds_path.exists():
        raise FileNotFoundError(f"dataset_npz_path not found: {ds_path}")

    out_dir = Path(cfg["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    with np.load(ds_path, allow_pickle=True) as npz:
        files = list(npz.files)
        mat_key = _pick_existing_key(files, cfg.get("material_key_candidates", ["inBinary"]))
        mats_all = _normalize_materials_to_N2HW(npz[mat_key])
        n = int(mats_all.shape[0])

        idx = cfg.get("sample_index", 0)
        if idx is None:
            rng = np.random.default_rng(int(cfg.get("random_seed", 0)))
            idx = int(rng.integers(0, n))
        idx = int(idx)
        if idx < 0 or idx >= n:
            raise IndexError(f"sample_index out of range: {idx} (N={n})")

        # abs fields
        abs_keys = cfg.get("abs_keys", {})
        kx = _pick_existing_key(files, abs_keys.get("x", ["disp_abs_x_16x16", "disp_abs_x"]))
        ky = _pick_existing_key(files, abs_keys.get("y", ["disp_abs_y_16x16", "disp_abs_y"]))
        kz = _pick_existing_key(files, abs_keys.get("z", ["disp_abs_z_16x16", "disp_abs_z"]))

        abs_x_all = _to_nhw(npz[kx], n_samples=n)
        abs_y_all = _to_nhw(npz[ky], n_samples=n)
        abs_z_all = _to_nhw(npz[kz], n_samples=n)

        # ensure 16x16
        if abs_x_all.shape[1:] != (16, 16):
            abs_x_all = _downsample_stride_nhw(abs_x_all, 16, 16)
        if abs_y_all.shape[1:] != (16, 16):
            abs_y_all = _downsample_stride_nhw(abs_y_all, 16, 16)
        if abs_z_all.shape[1:] != (16, 16):
            abs_z_all = _downsample_stride_nhw(abs_z_all, 16, 16)

        mat = mats_all[idx]
        abs_x = abs_x_all[idx]
        abs_y = abs_y_all[idx]
        abs_z = abs_z_all[idx]

        extras = {}
        if bool(cfg.get("load_extra", False)):
            extra_keys = cfg.get("extra_keys", {})
            if "corot_z" in extra_keys:
                try:
                    kcz = _pick_existing_key(files, extra_keys["corot_z"])
                    cz_all = _to_nhw(npz[kcz], n_samples=n)
                    if cz_all.shape[1:] != (16, 16):
                        cz_all = _downsample_stride_nhw(cz_all, 16, 16)
                    extras["corot_z"] = cz_all[idx]
                except Exception:
                    extras["corot_z"] = None

    # build panels
    mat_cat = _material_to_categories(mat)

    colors = cfg.get("material_colors", {})
    cmap_mat = ListedColormap([
        colors.get("none", "#FFFFFF"),
        colors.get("deg0", "#1f77b4"),
        colors.get("deg90", "#ff7f0e"),
        colors.get("overlap", "#9467bd"),
    ])
    norm_mat = BoundaryNorm([0, 1, 2, 3, 4], cmap_mat.N)

    disp_clip = float(cfg.get("disp_percentile_clip", 99.5))
    disp_sym = bool(cfg.get("disp_symmetric", True))
    disp_vlim_mode = str(cfg.get("disp_vlim_mode", "per_component")).strip().lower()
    disp_interp = str(cfg.get("disp_interpolation", "bicubic")).strip().lower()
    if disp_interp not in {"nearest", "bilinear", "bicubic"}:
        disp_interp = "bicubic"

    disp_cmap = _desaturate_cmap(cfg.get("disp_cmap", "RdBu_r"), amount=float(cfg.get("cmap_desaturate", 0.0)))

    if disp_vlim_mode == "unified":
        vmin, vmax = _compute_disp_vlim([abs_x, abs_y, abs_z], percentile_clip=disp_clip, symmetric=disp_sym)
        vmin_x = vmin_y = vmin_z = float(vmin)
        vmax_x = vmax_y = vmax_z = float(vmax)
    else:
        vmax_x = _compute_disp_vmax(abs_x, disp_clip)
        vmax_y = _compute_disp_vmax(abs_y, disp_clip)
        vmax_z = _compute_disp_vmax(abs_z, disp_clip)
        if disp_sym:
            vmin_x, vmin_y, vmin_z = -vmax_x, -vmax_y, -vmax_z
        else:
            vmin_x = float(np.percentile(abs_x, 100.0 - disp_clip))
            vmin_y = float(np.percentile(abs_y, 100.0 - disp_clip))
            vmin_z = float(np.percentile(abs_z, 100.0 - disp_clip))

    # Deformed surface coords (16×16)
    sx, sy = tuple(cfg.get("physical_size_xy", (45.0, 45.0)))
    xs = np.linspace(0.0, float(sx), 16, dtype=np.float64)
    ys = np.linspace(0.0, float(sy), 16, dtype=np.float64)
    X0, Y0 = np.meshgrid(xs, ys, indexing="xy")
    Xd = X0 + abs_x.astype(np.float64)
    Yd = Y0 + abs_y.astype(np.float64)
    Zd = abs_z.astype(np.float64)

    stride = int(max(1, cfg.get("surface_stride", 1)))
    Xs = Xd[::stride, ::stride]
    Ys = Yd[::stride, ::stride]
    Zs = Zd[::stride, ::stride]

    surface_cmap = _desaturate_cmap(cfg.get("surface_cmap", "cividis"), amount=float(cfg.get("cmap_desaturate", 0.55)))
    surface_alpha = float(cfg.get("surface_alpha", 1.0))

    prefix = str(cfg.get("output_prefix", "paper_material_deformation")).strip()

    # 1) 拆分导出（每一层/通道单独一张图，无任何标注）
    if bool(cfg.get("export_separate_layers", True)) and bool(cfg.get("save_svg", True)):
        # 材料两层（15×15）：白=0，彩色=1
        cmap_l0 = ListedColormap([colors.get("none", "#E2E2E2"), colors.get("deg0", "#6B8FB9")])
        cmap_l1 = ListedColormap([colors.get("none", "#E2E2E2"), colors.get("deg90", "#D8A15A")])
        layer0 = (mat[0] > 0.5).astype(np.int64)
        layer1 = (mat[1] > 0.5).astype(np.int64)
        _save_imshow_svg(out_dir / f"{prefix}_idx{idx}_material_layer0.svg", layer0, cmap=cmap_l0, figsize=(2.1, 2.1))
        _save_imshow_svg(out_dir / f"{prefix}_idx{idx}_material_layer1.svg", layer1, cmap=cmap_l1, figsize=(2.1, 2.1))

        # 材料分类图（none/0/90/overlap）
        _save_imshow_svg(out_dir / f"{prefix}_idx{idx}_material_categories.svg", mat_cat, cmap=cmap_mat, norm=norm_mat, figsize=(2.1, 2.1))

        # 位移三通道（16×16，统一色标）
        _save_imshow_svg(out_dir / f"{prefix}_idx{idx}_abs_x.svg", abs_x, cmap=disp_cmap, vmin=vmin_x, vmax=vmax_x, figsize=(2.3, 2.3), interpolation=disp_interp)
        _save_imshow_svg(out_dir / f"{prefix}_idx{idx}_abs_y.svg", abs_y, cmap=disp_cmap, vmin=vmin_y, vmax=vmax_y, figsize=(2.3, 2.3), interpolation=disp_interp)
        _save_imshow_svg(out_dir / f"{prefix}_idx{idx}_abs_z.svg", abs_z, cmap=disp_cmap, vmin=vmin_z, vmax=vmax_z, figsize=(2.3, 2.3), interpolation=disp_interp)

        # 3D 变形曲面（SVG）
        view = tuple(cfg.get("surface_view", (25, -60)))
        _save_surface_svg(
            out_dir / f"{prefix}_idx{idx}_deformed_surface.svg",
            Xs,
            Ys,
            Zs,
            cmap=surface_cmap,
            clip_percentile=float(cfg.get("disp_percentile_clip", 99.5)),
            view=(float(view[0]), float(view[1])),
            alpha=surface_alpha,
            figsize=(4.4, 3.2),
        )
        if bool(cfg.get("save_interactive_html", True)):
            plotly_colorscale = _mpl_cmap_to_plotly_colorscale(surface_cmap, n=64)
            _save_surface_html_plotly(
                out_dir / f"{prefix}_idx{idx}_deformed_surface.html",
                Xs,
                Ys,
                Zs,
                colorscale=plotly_colorscale,
                opacity=surface_alpha,
                plotly_cdn=str(cfg.get("plotly_cdn", "https://cdn.plot.ly/plotly-2.27.0.min.js")),
            )
        if bool(cfg.get("save_ppt_3d_model", False)) and str(cfg.get("ppt_3d_format", "obj")).lower() == "obj":
            _save_surface_obj_with_texture(
                out_dir / f"{prefix}_idx{idx}_deformed_surface",
                Xs,
                Ys,
                Zs,
                cmap=surface_cmap,
                clip_percentile=float(cfg.get("disp_percentile_clip", 99.5)),
                texture_size=int(cfg.get("ppt_texture_size", 1024)),
            )

    # 2) 可选：合成面板图（默认关闭；包含标题/色条等）
    out_png = out_dir / f"{prefix}_idx{idx}.png"
    if bool(cfg.get("export_combined_panel", False)):
        fig = plt.figure(figsize=tuple(cfg.get("figsize", (11.2, 4.2))))
        gs = fig.add_gridspec(1, 3, width_ratios=[1.1, 1.1, 1.6], wspace=0.25)
        ax0 = fig.add_subplot(gs[0, 0])
        ax1 = fig.add_subplot(gs[0, 1])
        ax2 = fig.add_subplot(gs[0, 2], projection="3d")

        ax0.imshow(mat_cat, cmap=cmap_mat, norm=norm_mat, interpolation="nearest")
        ax0.set_title("Material layout (15×15)")
        ax0.set_xticks([])
        ax0.set_yticks([])

        im1 = ax1.imshow(abs_z, cmap=disp_cmap, vmin=vmin_z, vmax=vmax_z, interpolation=disp_interp)
        ax1.set_title("abs_z (16×16)")
        ax1.set_xticks([])
        ax1.set_yticks([])
        fig.colorbar(im1, ax=ax1, fraction=0.046, pad=0.02).set_label("Displacement (mm)")

        view = tuple(cfg.get("surface_view", (25, -60)))
        ax2.plot_surface(Xs, Ys, Zs, cmap=surface_cmap, linewidth=0.0, antialiased=True, shade=False, alpha=surface_alpha)
        ax2.view_init(elev=float(view[0]), azim=float(view[1]))
        ax2.set_title("Deformed surface")
        ax2.set_xlabel("x (mm)")
        ax2.set_ylabel("y (mm)")
        ax2.set_zlabel("z (mm)")
        plt.tight_layout()

        if bool(cfg.get("save_png", False)):
            fig.savefig(out_png, dpi=int(cfg.get("dpi", 600)), bbox_inches="tight")
        if bool(cfg.get("save_pdf", False)):
            fig.savefig(out_dir / f"{prefix}_idx{idx}.pdf", bbox_inches="tight")
        plt.close(fig)

    # 同时保存一份元信息，便于论文复现
    meta = {
        "dataset_npz_path": str(cfg["dataset_npz_path"]),
        "sample_index": int(idx),
        "material_key": cfg.get("material_key_candidates"),
        "abs_keys_used": {"x": kx, "y": ky, "z": kz},
        "physical_size_xy": list(cfg.get("physical_size_xy", (45.0, 45.0))),
        "output_png": str(out_png) if bool(cfg.get("save_png", False)) else None,
        "output_pdf": str(out_dir / f"{prefix}_idx{idx}.pdf") if bool(cfg.get("save_pdf", False)) else None,
        "output_svgs": {
            "material_layer0": str(out_dir / f"{prefix}_idx{idx}_material_layer0.svg") if bool(cfg.get("save_svg", True)) else None,
            "material_layer1": str(out_dir / f"{prefix}_idx{idx}_material_layer1.svg") if bool(cfg.get("save_svg", True)) else None,
            "material_categories": str(out_dir / f"{prefix}_idx{idx}_material_categories.svg") if bool(cfg.get("save_svg", True)) else None,
            "abs_x": str(out_dir / f"{prefix}_idx{idx}_abs_x.svg") if bool(cfg.get("save_svg", True)) else None,
            "abs_y": str(out_dir / f"{prefix}_idx{idx}_abs_y.svg") if bool(cfg.get("save_svg", True)) else None,
            "abs_z": str(out_dir / f"{prefix}_idx{idx}_abs_z.svg") if bool(cfg.get("save_svg", True)) else None,
            "deformed_surface": str(out_dir / f"{prefix}_idx{idx}_deformed_surface.svg") if bool(cfg.get("save_svg", True)) else None,
        },
        "output_html": {
            "deformed_surface": str(out_dir / f"{prefix}_idx{idx}_deformed_surface.html") if bool(cfg.get("save_interactive_html", True)) else None,
        },
        "output_3d_model": {
            "obj": str(out_dir / f"{prefix}_idx{idx}_deformed_surface.obj") if bool(cfg.get("save_ppt_3d_model", False)) else None,
            "mtl": str(out_dir / f"{prefix}_idx{idx}_deformed_surface.mtl") if bool(cfg.get("save_ppt_3d_model", False)) else None,
            "texture": str(out_dir / f"{prefix}_idx{idx}_deformed_surface_texture.png") if bool(cfg.get("save_ppt_3d_model", False)) else None,
        },
        "extras_loaded": list(extras.keys()),
    }
    (out_dir / f"{prefix}_idx{idx}_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if bool(cfg.get("save_svg", True)):
        print(f"[OK] wrote SVGs: {out_dir} ({prefix}_idx{idx}_*.svg)")
    if bool(cfg.get("save_png", False)):
        print(f"[OK] wrote: {out_png}")
    if bool(cfg.get("save_pdf", False)):
        print(f"[OK] wrote: {out_dir / f'{prefix}_idx{idx}.pdf'}")
    return out_dir / f"{prefix}_idx{idx}_material_layer0.svg"


def main() -> None:
    export_one(EXPORT_CONFIG)


if __name__ == "__main__":
    main()
