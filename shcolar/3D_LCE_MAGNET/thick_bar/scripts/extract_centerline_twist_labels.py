# -*- coding: utf-8 -*-
"""Extract centerline and first-pass twist labels from voxel-center CSV.

This script is a Stage -1 prototype. It intentionally consumes the existing
`*_voxel_centers.csv` files rather than ODB files, so label definitions can be
tested without rerunning Abaqus.

Outputs:
    - centerline CSV: one row per frame/section.
    - twist CSV: material-frame vs Bishop-frame twist estimate.
    - summary JSON with validity counts and ranges.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np


EPS = 1.0e-12


def _normalize(vec: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vec))
    if norm < EPS:
        return np.zeros_like(vec)
    return vec / norm


def _rotation_from_a_to_b(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Return the minimum rotation matrix that maps unit vector a to b."""
    a = _normalize(a)
    b = _normalize(b)
    if np.linalg.norm(a) < EPS or np.linalg.norm(b) < EPS:
        return np.eye(3)

    v = np.cross(a, b)
    c = float(np.dot(a, b))
    if c > 1.0 - 1.0e-12:
        return np.eye(3)
    if c < -1.0 + 1.0e-12:
        # 180-degree case is rare for smooth centerlines. Pick a stable
        # perpendicular axis to avoid numerical randomness.
        axis = np.cross(a, np.array([0.0, 1.0, 0.0]))
        if np.linalg.norm(axis) < EPS:
            axis = np.cross(a, np.array([0.0, 0.0, 1.0]))
        axis = _normalize(axis)
        return _axis_angle_rotation(axis, math.pi)

    vx = np.array([
        [0.0, -v[2], v[1]],
        [v[2], 0.0, -v[0]],
        [-v[1], v[0], 0.0],
    ])
    return np.eye(3) + vx + vx @ vx * (1.0 / (1.0 + c))


def _axis_angle_rotation(axis: np.ndarray, angle: float) -> np.ndarray:
    axis = _normalize(axis)
    x, y, z = axis
    c = math.cos(angle)
    s = math.sin(angle)
    one_c = 1.0 - c
    return np.array([
        [c + x * x * one_c, x * y * one_c - z * s, x * z * one_c + y * s],
        [y * x * one_c + z * s, c + y * y * one_c, y * z * one_c - x * s],
        [z * x * one_c - y * s, z * y * one_c + x * s, c + z * z * one_c],
    ])


def _kabsch_rotation(source: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, bool]:
    """Fit a material-frame rotation from source points to target points.

    The source/target points must already be centered. A valid 3D frame needs at
    least three non-collinear points. Degenerate sections are marked invalid so
    they do not silently pollute twist labels.
    """
    if source.shape[0] < 3:
        return np.eye(3), False
    if np.linalg.matrix_rank(source, tol=1.0e-10) < 2:
        return np.eye(3), False

    h = source.T @ target
    u, _s, vt = np.linalg.svd(h)
    r = vt.T @ u.T
    if np.linalg.det(r) < 0.0:
        vt[-1, :] *= -1.0
        r = vt.T @ u.T
    return r, True


def load_voxel_center_csv(path: Path) -> dict[int, list[dict[str, float]]]:
    frames: dict[int, list[dict[str, float]]] = {}
    with path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            parsed: dict[str, float] = {}
            for key, value in row.items():
                if key in {"ix", "iy", "iz", "material_type", "frame_id"}:
                    parsed[key] = int(float(value))
                else:
                    parsed[key] = float(value)
            frames.setdefault(int(parsed["frame_id"]), []).append(parsed)
    return frames


def compute_centerline(frame_rows: list[dict[str, float]]) -> dict[int, np.ndarray]:
    by_ix: dict[int, list[np.ndarray]] = {}
    for row in frame_rows:
        by_ix.setdefault(int(row["ix"]), []).append(
            np.array([row["x_final"], row["y_final"], row["z_final"]], dtype=float)
        )
    return {ix: np.mean(points, axis=0) for ix, points in by_ix.items()}


def compute_tangents(centerline: dict[int, np.ndarray]) -> dict[int, np.ndarray]:
    indices = sorted(centerline)
    tangents: dict[int, np.ndarray] = {}
    for pos, ix in enumerate(indices):
        if pos == 0:
            raw = centerline[indices[1]] - centerline[ix]
        elif pos == len(indices) - 1:
            raw = centerline[ix] - centerline[indices[pos - 1]]
        else:
            raw = centerline[indices[pos + 1]] - centerline[indices[pos - 1]]
        tangents[ix] = _normalize(raw)
    return tangents


def compute_bishop_frames(tangents: dict[int, np.ndarray]) -> dict[int, np.ndarray]:
    """Compute Bishop frames as columns [tangent, normal, binormal]."""
    indices = sorted(tangents)
    frames: dict[int, np.ndarray] = {}
    if not indices:
        return frames

    t0 = tangents[indices[0]]
    normal = np.array([0.0, 1.0, 0.0])
    normal = normal - np.dot(normal, t0) * t0
    if np.linalg.norm(normal) < EPS:
        normal = np.array([0.0, 0.0, 1.0])
        normal = normal - np.dot(normal, t0) * t0
    normal = _normalize(normal)
    binormal = _normalize(np.cross(t0, normal))
    frames[indices[0]] = np.column_stack([t0, normal, binormal])

    prev_t = t0
    prev_normal = normal
    prev_binormal = binormal
    for ix in indices[1:]:
        t = tangents[ix]
        rot = _rotation_from_a_to_b(prev_t, t)
        normal = _normalize(rot @ prev_normal)
        binormal = _normalize(rot @ prev_binormal)
        frames[ix] = np.column_stack([t, normal, binormal])
        prev_t, prev_normal, prev_binormal = t, normal, binormal
    return frames


def compute_material_frames(frame_rows: list[dict[str, float]]) -> dict[int, tuple[np.ndarray, bool]]:
    by_ix: dict[int, list[dict[str, float]]] = {}
    for row in frame_rows:
        by_ix.setdefault(int(row["ix"]), []).append(row)

    frames: dict[int, tuple[np.ndarray, bool]] = {}
    for ix, rows in by_ix.items():
        p0 = np.array([[r["x0"], r["y0"], r["z0"]] for r in rows], dtype=float)
        p1 = np.array([[r["x_final"], r["y_final"], r["z_final"]] for r in rows], dtype=float)
        p0_centered = p0 - np.mean(p0, axis=0)
        p1_centered = p1 - np.mean(p1, axis=0)
        frames[ix] = _kabsch_rotation(p0_centered, p1_centered)
    return frames


def signed_twist_angle(material_frame: np.ndarray, bishop_frame: np.ndarray) -> float:
    tangent = bishop_frame[:, 0]
    bishop_normal = bishop_frame[:, 1]
    material_normal = material_frame[:, 1]

    # Project both normals into the plane perpendicular to the centerline
    # tangent. This isolates rotation around the tangent direction.
    b = _normalize(bishop_normal - np.dot(bishop_normal, tangent) * tangent)
    m = _normalize(material_normal - np.dot(material_normal, tangent) * tangent)
    if np.linalg.norm(b) < EPS or np.linalg.norm(m) < EPS:
        return float("nan")
    sin_value = float(np.dot(tangent, np.cross(b, m)))
    cos_value = float(np.dot(b, m))
    return math.atan2(sin_value, cos_value)


def unwrap_angles(indices: list[int], angles: dict[int, float]) -> dict[int, float]:
    values = np.array([angles[ix] for ix in indices], dtype=float)
    valid = np.isfinite(values)
    if not np.any(valid):
        return {ix: float("nan") for ix in indices}

    # np.unwrap cannot handle NaN segments directly. Fill invalid values with
    # nearest valid value for unwrap, then restore NaN afterwards.
    filled = values.copy()
    valid_positions = np.where(valid)[0]
    for i in range(len(filled)):
        if valid[i]:
            continue
        nearest = valid_positions[np.argmin(np.abs(valid_positions - i))]
        filled[i] = values[nearest]
    unwrapped = np.unwrap(filled)
    return {ix: (float(unwrapped[pos]) if valid[pos] else float("nan")) for pos, ix in enumerate(indices)}


def write_outputs(frames: dict[int, list[dict[str, float]]], output_dir: Path, case_name: str) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    centerline_path = output_dir / f"{case_name}_centerline.csv"
    twist_path = output_dir / f"{case_name}_twist.csv"
    summary_path = output_dir / f"{case_name}_label_summary.json"

    centerline_rows = []
    twist_rows = []
    summary = {"case_name": case_name, "frames": []}

    for frame_id in sorted(frames):
        frame_rows = frames[frame_id]
        centerline = compute_centerline(frame_rows)
        tangents = compute_tangents(centerline)
        bishop_frames = compute_bishop_frames(tangents)
        material_frames = compute_material_frames(frame_rows)
        indices = sorted(centerline)

        raw_twist = {}
        valid_count = 0
        for ix in indices:
            material_frame, valid = material_frames[ix]
            if valid and ix in bishop_frames:
                raw_twist[ix] = signed_twist_angle(material_frame, bishop_frames[ix])
                valid_count += 1
            else:
                raw_twist[ix] = float("nan")
        unwrapped = unwrap_angles(indices, raw_twist)

        temperature = float(frame_rows[0]["temperature"]) if frame_rows else float("nan")
        for ix in indices:
            r = centerline[ix]
            t = tangents[ix]
            centerline_rows.append([
                frame_id, temperature, ix,
                r[0], r[1], r[2],
                t[0], t[1], t[2],
            ])
            twist_rows.append([
                frame_id, temperature, ix,
                raw_twist[ix],
                unwrapped[ix],
                math.sin(unwrapped[ix]) if math.isfinite(unwrapped[ix]) else float("nan"),
                math.cos(unwrapped[ix]) if math.isfinite(unwrapped[ix]) else float("nan"),
                int(math.isfinite(unwrapped[ix])),
            ])

        finite_twist = [unwrapped[ix] for ix in indices if math.isfinite(unwrapped[ix])]
        summary["frames"].append({
            "frame_id": frame_id,
            "temperature": temperature,
            "sections": len(indices),
            "valid_twist_sections": valid_count,
            "twist_min_deg": math.degrees(min(finite_twist)) if finite_twist else None,
            "twist_max_deg": math.degrees(max(finite_twist)) if finite_twist else None,
            "twist_range_deg": math.degrees(max(finite_twist) - min(finite_twist)) if finite_twist else None,
        })

    with centerline_path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["frame_id", "temperature", "ix", "x", "y", "z", "tx", "ty", "tz"])
        writer.writerows(centerline_rows)

    with twist_path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["frame_id", "temperature", "ix", "twist_raw_rad", "twist_unwrapped_rad", "twist_sin", "twist_cos", "valid"])
        writer.writerows(twist_rows)

    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True, help="Input *_voxel_centers.csv file")
    parser.add_argument("--output-dir", required=True, help="Output directory")
    parser.add_argument("--case-name", default=None, help="Case name prefix")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    case_name = args.case_name or csv_path.stem.replace("_voxel_centers", "")
    frames = load_voxel_center_csv(csv_path)
    write_outputs(frames, Path(args.output_dir), case_name)


if __name__ == "__main__":
    main()
