# -*- coding: utf-8 -*-
"""
Run Benchmark B/C for Voxelyze-Abaqus validation.

Benchmark B:
    4 x 6 x 3 all-LCE 0-degree and all-LCE 90-degree designs.
    Voxelyze uses axial-only bonds by request.

Benchmark C:
    4 x 6 x 3 mixed design with 0-degree, 90-degree, passive, and void voxels.
    Voxelyze uses the selected face-diagonal setting.

The script compares voxel-center displacement vectors against Abaqus. For voided
designs, Voxelyze compacts simulator voxel IDs, so we build an explicit compact
index map from the design array before comparing coordinates.
"""

import csv
import json
import math
import os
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
OUT_ROOT = os.path.join(ROOT_DIR, 'result', 'benchmark_b_c')
VOXEL_SIZE = 1.0
TEMP_INITIAL = 25.0
TEMP_FINAL = 50.0


MATERIAL_DEFINITIONS = {
    '0': {'role': 'void'},
    '1': {'role': 'passive'},
    '2': {'role': 'lce', 'orientation': {'type': 'angle', 'angle': 0.0}},
    '3': {'role': 'lce', 'orientation': {'type': 'angle', 'angle': 90.0}},
}


def ensure_dir(path):
    if not os.path.exists(path):
        os.makedirs(path)


def write_json(path, payload):
    with open(path, 'w') as handle:
        json.dump(payload, handle, indent=2)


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
        '--voxel_size', str(VOXEL_SIZE),
        '--temp_initial', str(TEMP_INITIAL),
        '--temp_final', str(TEMP_FINAL),
    ]
    return subprocess.call(command, cwd=BEND_DIR)


def build_runtime_payload(case_name, npy_path, output_dir):
    return {
        'npy_file': npy_path,
        'design_index': 0,
        'job_name': case_name,
        'output_dir': output_dir,
        'save_csv': False,
        'sync_material_temperature_to_final': True,
        'material_definitions': MATERIAL_DEFINITIONS,
        'material_encoding': {'mode': 'benchmark'},
        'config_overrides': {
            'geometry': {'voxel_size': VOXEL_SIZE},
            'temperature': {
                'initial': TEMP_INITIAL,
                'final': TEMP_FINAL,
                'step_time': 1.0,
            },
            'mesh': {
                'global_seed': VOXEL_SIZE,
                'thickness_seed': VOXEL_SIZE,
                'z_divisions_per_voxel': 1,
            },
            'boundary_condition': {'type': 'bottom_3point'},
            'simulation': {'num_cpus': 1},
            'contact': {'enable_contact': False},
        },
    }


def load_abaqus_csv(path):
    rows = {}
    with open(path, 'r') as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            key = (int(row['ix']), int(row['iy']), int(row['iz']))
            rows[key] = {
                'material_type': int(row['material_type']),
                'ux': float(row['ux']),
                'uy': float(row['uy']),
                'uz': float(row['uz']),
            }
    return rows


def compact_voxelyze_index_map(design):
    """Map Voxelyze compact simulator IDs back to design-grid coordinates.

    Voxelyze skips structure entries with material ID 0, then numbers remaining
    voxels in x-fastest, y-next, z-slowest order. This map is required whenever
    void voxels are present; dense indexing would silently corrupt RMSE.
    """
    nx, ny, nz = design.shape
    mapping = {}
    sim_index = 0
    for iz in range(nz):
        for iy in range(ny):
            for ix in range(nx):
                if int(design[ix, iy, iz]) != 0:
                    mapping[sim_index] = (ix, iy, iz)
                    sim_index += 1
    return mapping


def compare_positions_to_abaqus(positions, abaqus_rows, design):
    id_to_grid = compact_voxelyze_index_map(design)
    sq = 0.0
    rel = []
    count = 0
    missing = 0
    for sim_id, key in id_to_grid.items():
        pos = positions.get(sim_id)
        if pos is None:
            missing += 1
            continue
        ix, iy, iz = key
        x0 = (ix + 0.5) * VOXEL_SIZE
        y0 = (iy + 0.5) * VOXEL_SIZE
        z0 = (iz + 0.5) * VOXEL_SIZE
        vox_u = [
            pos[0] * 1000.0 - x0,
            pos[1] * 1000.0 - y0,
            pos[2] * 1000.0 - z0,
        ]
        ab = abaqus_rows.get(key)
        if ab is None:
            missing += 1
            continue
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
        'missing_voxels': missing,
        'coord_rmse_mm': math.sqrt(sq / float(count)) if count else None,
        'mean_relative_error': sum(rel) / float(len(rel)) if rel else None,
    }


def material_and_director_from_code(code):
    code = int(code)
    if code == 0:
        return 0, (0.0, 0.0, 0.0)
    if code == 1:
        return 2, (0.0, 0.0, 0.0)
    if code == 2:
        return 1, (1.0, 0.0, 0.0)
    if code == 3:
        return 1, (0.0, 1.0, 0.0)
    raise ValueError('Unsupported benchmark material code: {}'.format(code))


def run_voxelyze_case(case_name, design, diagonal_enabled, diag_scale, extra_env=None):
    nx, ny, nz = design.shape

    def material_func(ix, iy, iz):
        mat_id, _director = material_and_director_from_code(design[ix, iy, iz])
        return mat_id

    def director_func(ix, iy, iz):
        _mat_id, director = material_and_director_from_code(design[ix, iy, iz])
        return director

    return voxdiag.run_case(
        case_name,
        nx, ny, nz,
        material_func,
        director_func,
        temp_amplitude=TEMP_FINAL - TEMP_INITIAL,
        diagonal_enabled=diagonal_enabled,
        diag_scale=diag_scale,
        stop_value=5000,
        history=False,
        bc_mode='case2_3point',
        timeout_seconds=180,
        extra_env=extra_env,
    )


def run_abaqus_reference(case_name, design, case_dir):
    ensure_dir(case_dir)
    npy_path = os.path.join(case_dir, case_name + '.npy')
    np.save(npy_path, design.astype(np.int32))

    runtime_json = os.path.join(case_dir, 'runtime_config.json')
    write_json(runtime_json, build_runtime_payload(case_name, npy_path, case_dir))

    code, elapsed = run_abaqus(runtime_json)
    odb_path = os.path.join(case_dir, case_name + '.odb')
    csv_path = os.path.join(case_dir, case_name + '_abaqus_centers.csv')
    extract_code = None
    if code == 0 and os.path.exists(odb_path):
        extract_code = extract_abaqus_csv(odb_path, npy_path, csv_path)
    return {
        'npy_path': npy_path,
        'runtime_json': runtime_json,
        'odb_path': odb_path,
        'csv_path': csv_path,
        'abaqus_return_code': code,
        'abaqus_elapsed_seconds': elapsed,
        'extract_return_code': extract_code,
    }


def make_case_b0():
    return np.full((4, 6, 3), 2, dtype=np.int32)


def make_case_b90():
    return np.full((4, 6, 3), 3, dtype=np.int32)


def make_case_c():
    design = np.full((4, 6, 3), 2, dtype=np.int32)
    design[:, 3:, :] = 3
    design[1:3, 2:4, 1] = 1
    design[0, 1, 1] = 0
    design[3, 4, 1] = 0
    design[1, 0, 2] = 0
    design[2, 5, 0] = 0
    return design


def summarize_design(design):
    summary = {}
    for value in sorted(set(int(v) for v in design.ravel())):
        summary[value] = int(np.sum(design == value))
    return summary


def run_one_case(case_name, design, diagonal_enabled, diag_scale):
    case_dir = os.path.join(OUT_ROOT, case_name)
    abaqus = run_abaqus_reference(case_name, design, case_dir)
    result = {
        'case_name': case_name,
        'design_summary': summarize_design(design),
        'diagonal_enabled': diagonal_enabled,
        'diag_scale': diag_scale,
        'abaqus_return_code': abaqus['abaqus_return_code'],
        'abaqus_elapsed_seconds': abaqus['abaqus_elapsed_seconds'],
        'extract_return_code': abaqus['extract_return_code'],
        'coord_rmse_mm': None,
        'mean_relative_error': None,
        'common_voxels': 0,
        'missing_voxels': 0,
        'voxelyze_return_code': None,
    }
    if abaqus['abaqus_return_code'] != 0 or abaqus['extract_return_code'] != 0:
        result['status'] = 'abaqus_failed'
        return result

    abaqus_rows = load_abaqus_csv(abaqus['csv_path'])
    vox = run_voxelyze_case(case_name, design, diagonal_enabled, diag_scale)
    cmp_row = compare_positions_to_abaqus(vox['positions'], abaqus_rows, design)
    result.update({
        'status': 'ok' if cmp_row['common_voxels'] else 'missing_voxelyze_output',
        'voxelyze_return_code': vox['return_code'],
        'coord_rmse_mm': cmp_row['coord_rmse_mm'],
        'mean_relative_error': cmp_row['mean_relative_error'],
        'common_voxels': cmp_row['common_voxels'],
        'missing_voxels': cmp_row['missing_voxels'],
    })
    return result


def write_rows(csv_path, rows):
    fieldnames = [
        'case_name', 'status', 'diagonal_enabled', 'diag_scale',
        'abaqus_return_code', 'extract_return_code', 'voxelyze_return_code',
        'abaqus_elapsed_seconds', 'coord_rmse_mm', 'mean_relative_error',
        'common_voxels', 'missing_voxels', 'design_summary',
    ]
    with open(csv_path, 'w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_markdown(md_path, rows):
    lines = []
    lines.append('# Benchmark B/C summary')
    lines.append('')
    lines.append('Geometry: 4 x 6 x 3 voxels')
    lines.append('Temperature: 25 C to 50 C')
    lines.append('Abaqus BC: bottom_3point')
    lines.append('Voxelyze BC: case2_3point approximation')
    lines.append('')
    lines.append('case_name,status,diagonal_enabled,diag_scale,coord_rmse_mm,mean_relative_error,common_voxels,missing_voxels,design_summary')
    for row in rows:
        lines.append('{case_name},{status},{diagonal_enabled},{diag_scale},{coord_rmse_mm},{mean_relative_error},{common_voxels},{missing_voxels},{design_summary}'.format(**row))
    with open(md_path, 'w') as handle:
        handle.write('\n'.join(lines) + '\n')


def main():
    ensure_dir(OUT_ROOT)
    diag_scale = 2.0
    rows = []
    rows.append(run_one_case('benchmark_b_all_lce_0deg_4x6x3', make_case_b0(), 0, 0.0))
    rows.append(run_one_case('benchmark_b_all_lce_90deg_4x6x3', make_case_b90(), 0, 0.0))
    rows.append(run_one_case('benchmark_c_mixed_4x6x3', make_case_c(), 1, diag_scale))

    csv_path = os.path.join(OUT_ROOT, 'benchmark_b_c_summary.csv')
    md_path = os.path.join(OUT_ROOT, 'benchmark_b_c_summary.md')
    write_rows(csv_path, rows)
    write_markdown(md_path, rows)
    print('Wrote {}'.format(csv_path))
    print('Wrote {}'.format(md_path))
    for row in rows:
        print('{case_name}: status={status}, rmse={coord_rmse_mm}, rel={mean_relative_error}'.format(**row))
    return 0


if __name__ == '__main__':
    sys.exit(main())
