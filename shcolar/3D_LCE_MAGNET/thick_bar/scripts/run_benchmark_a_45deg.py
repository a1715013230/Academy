# -*- coding: utf-8 -*-
"""
Benchmark A: uniform 45-degree director field.

This benchmark activates the alpha_xy term that Case 2 cannot test. It runs:
1. Abaqus high-fidelity reference with all voxels coded as 45-degree LCE
2. Voxelyze axial-only
3. Voxelyze face-diagonal with the current off-diagonal-only thermal formula

The script writes a compact summary so we can decide whether face-diagonal bonds
provide a real benefit when off-axis directors are present.
"""

import csv
import json
import math
import os
import shutil
import subprocess
import sys
import time

import numpy as np

import run_voxelyze_diagnostics as voxdiag


ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PROJECT_ROOT = os.path.abspath(os.path.join(ROOT_DIR, '..'))
BEND_DIR = os.path.join(PROJECT_ROOT, 'FEM', 'bend_2material')
ABAQUS_RUNNER = os.path.join(BEND_DIR, 'benchmark_from_original.py')
EXTRACTOR = os.path.join(BEND_DIR, 'extract_voxel_centers.py')
OUT_ROOT = os.path.join(ROOT_DIR, 'result', 'benchmark_a_45deg')


def ensure_dir(path):
    if not os.path.exists(path):
        os.makedirs(path)


def write_json(path, payload):
    with open(path, 'w') as handle:
        json.dump(payload, handle, indent=2)


def save_design(path):
    design = np.full((6, 6, 2), 5, dtype=np.int32)
    np.save(path, design)
    return design


def build_runtime_payload(npy_path, output_dir):
    return {
        'npy_file': npy_path,
        'design_index': 0,
        'job_name': 'benchmark_a_uniform_45deg',
        'output_dir': output_dir,
        'save_csv': False,
        'sync_material_temperature_to_final': True,
        'material_definitions': {
            '0': {'role': 'void'},
            '5': {'role': 'lce', 'orientation': {'type': 'angle', 'angle': 45.0}},
        },
        'material_encoding': {'mode': 'benchmark'},
        'config_overrides': {
            'geometry': {'voxel_size': 1.0},
            'temperature': {'initial': 25.0, 'final': 50.0, 'step_time': 1.0},
            'mesh': {
                'global_seed': 1.0,
                'thickness_seed': 1.0,
                'z_divisions_per_voxel': 1,
            },
            'boundary_condition': {'type': 'bottom_3point'},
            'simulation': {'num_cpus': 1},
            'contact': {'enable_contact': False},
        },
    }


def run_abaqus(runtime_json):
    command = [
        'cmd.exe', '/c', 'abaqus', 'cae',
        'noGUI={}'.format(ABAQUS_RUNNER),
        '--', runtime_json,
    ]
    start = time.time()
    code = subprocess.call(command, cwd=BEND_DIR)
    return code, time.time() - start


def extract_abaqus_csv(odb_path, npy_path, csv_path):
    command = [
        'cmd.exe', '/c', 'abaqus', 'python', EXTRACTOR, '--',
        odb_path, npy_path, csv_path,
        '--voxel_size', '1.0',
        '--temp_initial', '25.0',
        '--temp_final', '50.0',
    ]
    return subprocess.call(command, cwd=BEND_DIR)


def load_abaqus_csv(path):
    rows = {}
    with open(path, 'r') as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            key = (int(row['ix']), int(row['iy']), int(row['iz']))
            rows[key] = {
                'ux': float(row['ux']),
                'uy': float(row['uy']),
                'uz': float(row['uz']),
            }
    return rows


def compare_positions_to_abaqus(positions, abaqus_rows, nx=6, ny=6, nz=2):
    sq = 0.0
    rel = []
    count = 0
    for iz in range(nz):
        for iy in range(ny):
            for ix in range(nx):
                pos = positions.get(voxdiag.voxel_id(ix, iy, iz, nx, ny))
                if pos is None:
                    continue
                x0 = (ix + 0.5)
                y0 = (iy + 0.5)
                z0 = (iz + 0.5)
                vox_u = [pos[0] * 1000.0 - x0, pos[1] * 1000.0 - y0, pos[2] * 1000.0 - z0]
                ab = abaqus_rows[(ix, iy, iz)]
                ab_u = [ab['ux'], ab['uy'], ab['uz']]
                diff = [vox_u[i] - ab_u[i] for i in range(3)]
                diff_mag = math.sqrt(sum(d * d for d in diff))
                ab_mag = math.sqrt(sum(a * a for a in ab_u))
                sq += diff_mag * diff_mag
                if ab_mag > 1.0e-12:
                    rel.append(diff_mag / ab_mag)
                count += 1
    return {
        'common_voxels': count,
        'coord_rmse_mm': math.sqrt(sq / float(count)) if count else None,
        'mean_relative_error': sum(rel) / float(len(rel)) if rel else None,
    }


def run_vox_case(name, diagonal_enabled, diag_scale, extra_env=None):
    root2 = math.sqrt(0.5)
    case = voxdiag.run_case(
        name,
        6, 6, 2,
        lambda ix, iy, iz: 1,
        lambda ix, iy, iz: (root2, root2, 0.0),
        temp_amplitude=25.0,
        diagonal_enabled=diagonal_enabled,
        diag_scale=diag_scale,
        stop_value=5000,
        history=False,
        bc_mode='case2_3point',
        extra_env=extra_env,
    )
    return case


def write_summary(path, lines):
    with open(path, 'w') as handle:
        handle.write('\n'.join(lines) + '\n')


def append_markdown_table(lines, headers, rows):
    """Append a Markdown table instead of raw CSV text."""
    lines.append('| {} |'.format(' | '.join(headers)))
    lines.append('|{}|'.format('|'.join(['---'] * len(headers))))
    for row in rows:
        lines.append('| {} |'.format(' | '.join(str(value) for value in row)))


def main():
    ensure_dir(OUT_ROOT)
    design_path = os.path.join(OUT_ROOT, 'benchmark_a_uniform_45deg.npy')
    save_design(design_path)

    runtime_json = os.path.join(OUT_ROOT, 'runtime_config.json')
    payload = build_runtime_payload(design_path, OUT_ROOT)
    write_json(runtime_json, payload)

    lines = []
    lines.append('# Benchmark A 45-degree director summary')
    lines.append('')
    lines.append('## 配置文件')
    lines.append('')
    append_markdown_table(
        lines,
        ['项目', '路径'],
        [
            ['design_npy', design_path],
            ['runtime_json', runtime_json],
        ],
    )

    print('Running Abaqus benchmark A...')
    abaqus_code, abaqus_elapsed = run_abaqus(runtime_json)

    odb_path = os.path.join(OUT_ROOT, 'benchmark_a_uniform_45deg.odb')
    abaqus_csv = os.path.join(OUT_ROOT, 'benchmark_a_uniform_45deg_abaqus_centers.csv')
    if abaqus_code == 0 and os.path.exists(odb_path):
        print('Extracting Abaqus centers...')
        extract_code = extract_abaqus_csv(odb_path, design_path, abaqus_csv)
    else:
        extract_code = 1
    lines.append('')
    lines.append('## Abaqus 运行状态')
    lines.append('')
    append_markdown_table(
        lines,
        ['项目', '值'],
        [
            ['abaqus_return_code', abaqus_code],
            ['abaqus_elapsed_seconds', '{:.2f}'.format(abaqus_elapsed)],
            ['extract_return_code', extract_code if abaqus_code == 0 and os.path.exists(odb_path) else 'skipped'],
        ],
    )

    if abaqus_code != 0 or extract_code != 0 or not os.path.exists(abaqus_csv):
        lines.append('status: blocked before Voxelyze comparison because Abaqus reference is unavailable')
        summary = os.path.join(OUT_ROOT, 'benchmark_a_summary.md')
        write_summary(summary, lines)
        print('Wrote {}'.format(summary))
        return 1

    abaqus_rows = load_abaqus_csv(abaqus_csv)

    rows = []
    vox_cases = [
        ('vox_axial_only', 0, 1.0),
        ('vox_diag_scale_1', 1, 1.0),
        ('vox_diag_scale_01', 1, 0.1),
        ('vox_diag_scale_001', 1, 0.01),
    ]
    for name, diag_enabled, diag_scale in vox_cases:
        print('Running {}'.format(name))
        case = run_vox_case(name, diag_enabled, diag_scale)
        cmp_row = compare_positions_to_abaqus(case['positions'], abaqus_rows)
        rows.append((name, diag_enabled, diag_scale, case['return_code'], cmp_row))

    lines.append('')
    lines.append('## Voxelyze vs Abaqus')
    lines.append('')
    table_rows = []
    for name, diag_enabled, diag_scale, return_code, cmp_row in rows:
        table_rows.append([
            name,
            diag_enabled,
            diag_scale,
            return_code,
            cmp_row['coord_rmse_mm'],
            cmp_row['mean_relative_error'],
            cmp_row['common_voxels'],
        ])
    append_markdown_table(
        lines,
        ['name', 'diagonal_enabled', 'diag_scale', 'return_code', 'coord_rmse_mm', 'mean_relative_error', 'common_voxels'],
        table_rows,
    )

    axial = [r for r in rows if r[0] == 'vox_axial_only'][0][4]['coord_rmse_mm']
    best = min(rows, key=lambda r: r[4]['coord_rmse_mm'] if r[4]['coord_rmse_mm'] is not None else 1e9)
    lines.append('')
    lines.append('## 最优结果')
    lines.append('')
    best_rows = [
        ['best_case', best[0]],
        ['best_rmse_mm', best[4]['coord_rmse_mm']],
        ['axial_only_rmse_mm', axial],
    ]
    if best[4]['coord_rmse_mm'] is not None and axial is not None:
        best_rows.append(['best_minus_axial_rmse_mm', best[4]['coord_rmse_mm'] - axial])
    append_markdown_table(lines, ['项目', '值'], best_rows)

    summary = os.path.join(OUT_ROOT, 'benchmark_a_summary.md')
    write_summary(summary, lines)
    print('Wrote {}'.format(summary))
    return 0


if __name__ == '__main__':
    sys.exit(main())
