# -*- coding: utf-8 -*-
"""
Collect or run Benchmark A diagonal-scale points.

Benchmark A uses a uniform 45-degree director field, so alpha_xy is active.
This script reuses the Abaqus reference created by run_benchmark_a_45deg.py and
records each Voxelyze scale independently. Each run is protected by a timeout so
unstable scales cannot block the whole experiment.
"""

import csv
import os
import sys

import run_benchmark_a_45deg as bench
import run_voxelyze_diagnostics as voxdiag


SCALES = [0.25, 0.5, 0.75, 1.0, 1.25, 2.0]


def case_name_for_scale(scale):
    return 'benchmark_a_diag_scale_{:04d}'.format(int(round(scale * 1000)))


def load_existing_case(name):
    xml_path = os.path.join(voxdiag.OUT_ROOT, name, 'fitnessFiles', name + '.xml')
    if not os.path.exists(xml_path):
        return None
    return {
        'name': name,
        'return_code': 0,
        'positions': voxdiag.parse_positions(xml_path),
        'xml_path': xml_path,
    }


def run_or_load_case(scale, force=False):
    name = case_name_for_scale(scale)
    if not force:
        existing = load_existing_case(name)
        if existing is not None:
            return existing
    return bench.run_vox_case(name, 1, scale)


def main():
    force = '--force' in sys.argv
    abaqus_csv = os.path.join(bench.OUT_ROOT, 'benchmark_a_uniform_45deg_abaqus_centers.csv')
    if not os.path.exists(abaqus_csv):
        raise RuntimeError('Missing Abaqus reference CSV: {}'.format(abaqus_csv))

    abaqus_rows = bench.load_abaqus_csv(abaqus_csv)
    rows = []

    axial = load_existing_case('vox_axial_only')
    if axial is None or force:
        axial = bench.run_vox_case('vox_axial_only', 0, 1.0)
    axial_cmp = bench.compare_positions_to_abaqus(axial['positions'], abaqus_rows)
    rows.append({
        'name': 'vox_axial_only',
        'diagonal_enabled': 0,
        'diag_scale': 0.0,
        'return_code': axial['return_code'],
        'status': 'ok' if axial_cmp['common_voxels'] else 'missing_output',
        'coord_rmse_mm': axial_cmp['coord_rmse_mm'],
        'mean_relative_error': axial_cmp['mean_relative_error'],
        'common_voxels': axial_cmp['common_voxels'],
    })

    for scale in SCALES:
        case = run_or_load_case(scale, force=force)
        cmp_row = bench.compare_positions_to_abaqus(case['positions'], abaqus_rows)
        rows.append({
            'name': case_name_for_scale(scale),
            'diagonal_enabled': 1,
            'diag_scale': scale,
            'return_code': case['return_code'],
            'status': 'ok' if cmp_row['common_voxels'] else 'missing_output',
            'coord_rmse_mm': cmp_row['coord_rmse_mm'],
            'mean_relative_error': cmp_row['mean_relative_error'],
            'common_voxels': cmp_row['common_voxels'],
        })

    csv_path = os.path.join(bench.OUT_ROOT, 'benchmark_a_diag_scale_sweep.csv')
    fieldnames = [
        'name', 'diagonal_enabled', 'diag_scale', 'return_code', 'status',
        'coord_rmse_mm', 'mean_relative_error', 'common_voxels',
    ]
    with open(csv_path, 'w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    ok_rows = [r for r in rows if r['coord_rmse_mm'] is not None]
    best = min(ok_rows, key=lambda r: r['coord_rmse_mm'])
    axial_rmse = rows[0]['coord_rmse_mm']

    md_path = os.path.join(bench.OUT_ROOT, 'benchmark_a_diag_scale_sweep.md')
    lines = []
    lines.append('# Benchmark A diagonal scale sweep')
    lines.append('')
    lines.append('abaqus_reference_csv: {}'.format(abaqus_csv))
    lines.append('csv: {}'.format(csv_path))
    lines.append('')
    lines.append('name,diagonal_enabled,diag_scale,return_code,status,coord_rmse_mm,mean_relative_error,common_voxels')
    for row in rows:
        lines.append('{name},{diagonal_enabled},{diag_scale},{return_code},{status},{coord_rmse_mm},{mean_relative_error},{common_voxels}'.format(**row))
    lines.append('')
    lines.append('best_case: {}'.format(best['name']))
    lines.append('best_diag_scale: {}'.format(best['diag_scale']))
    lines.append('best_rmse_mm: {}'.format(best['coord_rmse_mm']))
    lines.append('axial_only_rmse_mm: {}'.format(axial_rmse))
    lines.append('rmse_improvement_percent: {}'.format(100.0 * (axial_rmse - best['coord_rmse_mm']) / axial_rmse))
    with open(md_path, 'w') as handle:
        handle.write('\n'.join(lines) + '\n')

    print('Wrote {}'.format(csv_path))
    print('Wrote {}'.format(md_path))
    print('best_case: {}'.format(best['name']))
    print('best_rmse_mm: {}'.format(best['coord_rmse_mm']))


if __name__ == '__main__':
    main()
