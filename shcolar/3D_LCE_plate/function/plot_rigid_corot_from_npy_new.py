#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
从 .npy/.npz 中随机取一个样本，做 Kabsch 刚体分解，输出刚体 (rigid) 与共回转 (corot) 曲面的 2D/3D 可视化。
适用于论文 Fig.2(a) 共回转分解示意图。

配置集中在 VIS_CFG 字典，直接改后运行：
    python function/plot_rigid_corot_from_npy_new.py
"""

from __future__ import annotations

import sys
import random
from pathlib import Path
from typing import Tuple, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import colors as mcolors

# 确保能找到 inverse_design/framework 下的分解函数
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inverse_design.framework.plot_corot_decomposition_figure import decompose_abs_displacement_corot


# 集中配置（论文版）
VIS_CFG = {
    # ========== 数据源 ==========
    "npy_path": r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp1_materials_abs&corot.npz",
    "npz_key": None,           # .npz 时指定键；None 自动（优先 disp_abs_x/y/z）
    "sample_index": None,      # 样本索引；None 随机

    # ========== 输出设置 ==========
    "out_dir": r"results\_rigid_corot_viz",
    "out_format": "svg",       # "svg" (矢量图，推荐) 或 "png" (位图)
    "out_name": "corot_decomposition_2d",  # 不含扩展名
    "out_name_3d": "corot_decomposition_3d",
    "dpi": 300,                # PNG 输出时的 DPI

    # ========== 物理参数 ==========
    "size_xy": (45.0, 45.0),   # 物理尺寸 (x,y)，单位 mm

    # ========== 2D 热力图配置 ==========
    "save_2d": True,
    "cmap_2d": {
        "rigid": "RdBu_r",     # 刚体位移：红蓝发散
        "corot": "RdBu_r",     # 共回转位移：红蓝发散
        "abs": "viridis",      # 绝对位移：连续色
    },
    "show_colorbar": True,
    "show_ticks": False,       # 论文图通常不显示刻度
    "show_titles": True,       # 子图标题
    "show_suptitle": False,    # 总标题（论文中用 caption 代替）
    "title_fontsize": 10,
    "colorbar_fontsize": 8,

    # ========== 3D 曲面配置 ==========
    "save_3d": True,
    "cmap_3d": {
        "rigid": "RdBu_r",
        "corot": "RdBu_r",
        "abs": "viridis",
    },
    "show_3d_zlabel": False,   # 不显示 Z 轴标签，避免与色条重叠
    "show_3d_grid": True,      # 显示网格
    "view_elev": 24,           # 仰角
    "view_azim": -55,          # 方位角

    # ========== Matplotlib 全局样式 ==========
    "mpl": {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 10,
        "axes.labelsize": 10,
        "axes.titlesize": 10,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 9,
        "figure.dpi": 120,
        "savefig.dpi": 300,
        "savefig.facecolor": "white",
        "savefig.edgecolor": "none",
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.05,
        "axes.linewidth": 0.8,
        "axes.edgecolor": "#333333",
        "axes.grid": False,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "svg.fonttype": "none",  # 保持文字可编辑
        "pdf.fonttype": 42,      # TrueType 字体
    },
}


def _pick_npz_array(npz: np.lib.npyio.NpzFile, npz_key: str | None) -> Tuple[np.ndarray, str, List[str]]:
    keys = list(npz.keys())
    if not keys:
        raise ValueError("npz is empty.")
    if npz_key is not None:
        if npz_key not in npz:
            raise KeyError(f"npz missing key {npz_key!r}; available keys: {keys}")
        return np.asarray(npz[npz_key]), npz_key, keys
    for k in keys:
        arr = np.asarray(npz[k])
        if 3 in arr.shape and arr.ndim in (3, 4):
            return arr, k, keys
    return np.asarray(npz[keys[0]]), keys[0], keys


def _to_chw3(arr: np.ndarray) -> np.ndarray:
    a = np.asarray(arr, dtype=np.float32)
    shp = a.shape
    if a.ndim == 3 and a.shape[0] == 3:
        return a
    if a.ndim == 4 and a.shape[1] == 3:
        return a
    if a.ndim == 3 and a.shape[-1] == 3:
        return np.moveaxis(a, -1, 0)
    if a.ndim == 4 and a.shape[-1] == 3:
        return np.moveaxis(a, -1, 1)

    def _maybe_square(x: np.ndarray) -> np.ndarray | None:
        if x.ndim == 2 and x.shape[0] == 3:
            L = x.shape[1]
            h = int(np.sqrt(L))
            if h * h == L:
                return x.reshape(3, h, h)
        if x.ndim == 3 and x.shape[1] == 3:
            L = x.shape[2]
            h = int(np.sqrt(L))
            if h * h == L:
                return x.reshape(x.shape[0], 3, h, h)
        return None

    sq = _maybe_square(a)
    if sq is not None:
        return sq.astype(np.float32)
    raise ValueError(f"cannot reshape array to (3,H,W); got shape {shp}, need a channel dim=3.")


def _load_sample(path: Path, idx: int | None, npz_key: str | None = None) -> np.ndarray:
    if path.suffix.lower() == ".npz":
        npz = np.load(path)
        all_keys = list(npz.keys())
        required = ["disp_abs_x", "disp_abs_y", "disp_abs_z"]
        if all(k in npz for k in required):
            arr_x = np.asarray(npz["disp_abs_x"])
            n = arr_x.shape[-1]
            if idx is None:
                idx = random.randrange(n)
            if idx < 0 or idx >= n:
                raise IndexError(f"index {idx} out of range for npz samples {n}")

            def _pick(a: np.ndarray) -> np.ndarray:
                s = a[..., idx]
                if s.ndim == 3 and s.shape[-1] == 1:
                    s = s[..., 0]
                return np.asarray(s, dtype=np.float32)

            sample = np.stack([_pick(npz[k]) for k in required], axis=0)
            print(f"[info] npz keys={all_keys}, using disp_abs_*; sample idx={idx}, shape={sample.shape}")
            return sample

        arr, key_used, all_keys = _pick_npz_array(npz, npz_key)
        print(f"[info] npz keys={all_keys}, using key={key_used!r}, shape={arr.shape}")
    else:
        arr = np.load(path)
        print(f"[info] npy shape={arr.shape}")

    arr = _to_chw3(arr)

    if arr.ndim == 4:
        n = arr.shape[0]
        if idx is None:
            idx = np.random.randint(0, n)
        if idx < 0 or idx >= n:
            raise IndexError(f"index {idx} out of range for array length {n}")
        sample = arr[idx]
        print(f"[info] using sample index {idx}/{n}")
    elif arr.ndim == 3:
        sample = arr
        print("[info] using single sample (3,H,W)")
    else:
        raise ValueError(f"expect array of shape (N,3,H,W) or (3,H,W), got {arr.shape}")

    return sample.astype(np.float32)


def _imshow(
    ax,
    data: np.ndarray,
    title: str,
    cmap: str,
    vmin: float | None = None,
    vmax: float | None = None,
    *,
    show_colorbar: bool = True,
    show_ticks: bool = False,
    show_title: bool = True,
    title_fontsize: float = 10,
    colorbar_fontsize: float = 8,
):
    im = ax.imshow(data, origin="upper", cmap=cmap, vmin=vmin, vmax=vmax,
                   interpolation="nearest", aspect="equal")
    if show_title:
        ax.set_title(title, fontsize=title_fontsize, pad=4)
    if show_ticks:
        ax.set_xticks([0, data.shape[1] - 1])
        ax.set_yticks([0, data.shape[0] - 1])
        ax.tick_params(axis="both", labelsize=colorbar_fontsize)
    else:
        ax.set_xticks([])
        ax.set_yticks([])
    # 论文图：去掉四边框线
    for spine in ax.spines.values():
        spine.set_visible(False)
    if show_colorbar:
        cb = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04, aspect=20)
        cb.ax.tick_params(labelsize=colorbar_fontsize, width=0.5, length=2)
        cb.outline.set_linewidth(0.5)
    return im


def _style_3d_axes(ax, sx: float, sy: float, cfg: dict) -> None:
    ax.set_xlabel("X (mm)", fontsize=8, labelpad=2)
    ax.set_ylabel("Y (mm)", fontsize=8, labelpad=2)
    if cfg.get("show_3d_zlabel", False):
        ax.set_zlabel("Z (mm)", fontsize=8, labelpad=4)
    else:
        ax.set_zlabel("")
        ax.set_zticks([])
    ax.view_init(elev=cfg.get("view_elev", 24), azim=cfg.get("view_azim", -55))
    ax.set_xticks(np.linspace(0, sx, 3))
    ax.set_yticks(np.linspace(0, sy, 3))
    ax.tick_params(pad=1, labelsize=7)
    if cfg.get("show_3d_grid", True):
        for axis in [ax.xaxis, ax.yaxis, ax.zaxis]:
            axis._axinfo["grid"].update({"linewidth": 0.4, "linestyle": "-", "color": "#e0e0e0"})
            axis.pane.set_facecolor((0.98, 0.98, 0.98, 0.5))
            axis.pane.set_edgecolor("#e0e0e0")
    else:
        ax.grid(False)
        for axis in [ax.xaxis, ax.yaxis, ax.zaxis]:
            axis.pane.set_facecolor((1, 1, 1, 0))
            axis.pane.set_edgecolor((1, 1, 1, 0))


def _save_fig(fig, out_dir: Path, name: str, fmt: str, dpi: int) -> Path:
    out_path = out_dir / f"{name}.{fmt}"
    fig.savefig(out_path, dpi=dpi, facecolor="white", transparent=False)
    plt.close(fig)
    print(f"[done] saved {out_path}")
    return out_path


def main():
    cfg = dict(VIS_CFG)
    np.random.seed()

    # 应用全局样式
    mpl_cfg = cfg.get("mpl", {})
    if mpl_cfg:
        plt.rcParams.update(mpl_cfg)

    # 加载数据 & 分解
    npy_path = Path(cfg["npy_path"])
    sample = _load_sample(npy_path, cfg.get("sample_index", None), cfg.get("npz_key", None))
    res = decompose_abs_displacement_corot(sample, size_xy=tuple(cfg.get("size_xy", (1.0, 1.0))))

    rigid_z = res.pose_disp[2]
    corot_z = res.corot_disp[2]
    abs_z = sample[2]

    out_dir = Path(cfg["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    fmt = cfg.get("out_format", "svg")
    dpi = cfg.get("dpi", 300)

    # 公共绘图参数
    show_cb = cfg.get("show_colorbar", True)
    show_ticks = cfg.get("show_ticks", False)
    show_titles = cfg.get("show_titles", True)
    title_fs = cfg.get("title_fontsize", 10)
    cb_fs = cfg.get("colorbar_fontsize", 8)

    # ========== 2D 热力图 ==========
    if cfg.get("save_2d", True):
        cmap_2d = cfg.get("cmap_2d", {})
        cmaps = [
            str(cmap_2d.get("rigid", "RdBu_r")),
            str(cmap_2d.get("corot", "RdBu_r")),
            str(cmap_2d.get("abs", "viridis")),
        ]
        # rigid 用对称范围（中心 0）
        rigid_lim = float(np.max(np.abs(rigid_z)))
        # corot 用对称范围
        corot_lim = float(np.max(np.abs(corot_z)))

        titles_2d = [
            r"$u_z^{\mathrm{rig}}$ (rigid-body)",
            r"$u_z^{\mathrm{res}}$ (corotational)",
            r"$u_z = u_z^{\mathrm{rig}} + u_z^{\mathrm{res}}$",
        ]
        data_2d = [rigid_z, corot_z, abs_z]
        vranges = [
            (-rigid_lim, rigid_lim),
            (-corot_lim, corot_lim),
            (None, None),  # abs 用自适应范围
        ]

        fig, axes = plt.subplots(1, 3, figsize=(10, 3.0), constrained_layout=True)
        for i, ax in enumerate(axes):
            _imshow(
                ax, data_2d[i], titles_2d[i], cmap=cmaps[i],
                vmin=vranges[i][0], vmax=vranges[i][1],
                show_colorbar=show_cb, show_ticks=show_ticks,
                show_title=show_titles, title_fontsize=title_fs,
                colorbar_fontsize=cb_fs,
            )

        # 在 rigid 和 corot 之间加 "+" 号，corot 和 abs 之间加 "=" 号
        fig.text(0.355, 0.50, "+", ha="center", va="center", fontsize=16, fontweight="bold")
        fig.text(0.665, 0.50, "=", ha="center", va="center", fontsize=16, fontweight="bold")

        _save_fig(fig, out_dir, cfg.get("out_name", "corot_decomposition_2d"), fmt, dpi)

    # ========== 3D 曲面 ==========
    if cfg.get("save_3d", True):
        sx, sy = cfg.get("size_xy", (1.0, 1.0))
        h, w = abs_z.shape
        XX, YY = np.meshgrid(
            np.linspace(0, sx, w, dtype=np.float32),
            np.linspace(0, sy, h, dtype=np.float32),
        )

        cmap_3d = cfg.get("cmap_3d", {})
        cmaps_3d = [
            str(cmap_3d.get("rigid", "RdBu_r")),
            str(cmap_3d.get("corot", "RdBu_r")),
            str(cmap_3d.get("abs", "viridis")),
        ]
        titles_3d = [
            r"$u_z^{\mathrm{rig}}$",
            r"$u_z^{\mathrm{res}}$",
            r"$u_z$",
        ]
        data_3d = [rigid_z, corot_z, abs_z]

        # corot/abs 共享 z 轴和色条范围
        z_min = float(min(np.min(corot_z), np.min(abs_z)))
        z_max = float(max(np.max(corot_z), np.max(abs_z)))
        norm_shared = mcolors.Normalize(vmin=z_min, vmax=z_max)

        fig3 = plt.figure(figsize=(11, 3.5), constrained_layout=True)
        for i in range(3):
            ax = fig3.add_subplot(1, 3, i + 1, projection="3d")
            use_norm = norm_shared if i in (1, 2) else None
            surf = ax.plot_surface(
                XX, YY, data_3d[i],
                cmap=cmaps_3d[i], norm=use_norm,
                linewidth=0, antialiased=True,
                edgecolor="none", shade=True,
                rstride=1, cstride=1,
            )
            ax.set_title(titles_3d[i], fontsize=title_fs, pad=4)
            _style_3d_axes(ax, sx, sy, cfg)
            if i in (1, 2):
                ax.set_zlim(z_min, z_max)
            cb = fig3.colorbar(surf, ax=ax, shrink=0.6, pad=0.08, aspect=15)
            cb.ax.tick_params(labelsize=7, width=0.5, length=2)
            cb.outline.set_linewidth(0.5)

        _save_fig(fig3, out_dir, cfg.get("out_name_3d", "corot_decomposition_3d"), fmt, dpi)


if __name__ == "__main__":
    main()
