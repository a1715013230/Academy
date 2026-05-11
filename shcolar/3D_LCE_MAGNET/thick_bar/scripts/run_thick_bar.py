# -*- coding: utf-8 -*-
"""
30x3x3 thick-bar Abaqus runner.

This script reuses the validated benchmark runner and only overrides the parts
that are specific to the new thick-bar line:
    1. material code system: void / passive / 0 / 45 / 90 / 135
    2. geometry scale: voxel_size = 2 mm
    3. thermal load: 25 -> 80 C
    4. mesh density: 3 x 3 x 3 elements per voxel
    5. field output at prescribed temperature snapshots
"""

import os
import sys


if '__file__' in globals():
    THIS_FILE = __file__
else:
    THIS_FILE = sys.argv[0]

THIS_DIR = os.path.dirname(os.path.abspath(THIS_FILE))
PROJECT_ROOT = os.path.abspath(os.path.join(THIS_DIR, '..', '..'))
BEND_DIR = os.path.join(PROJECT_ROOT, 'FEM', 'bend_2material')

if not os.path.exists(BEND_DIR):
    fallback_root = os.path.join(os.getcwd(), '3D_LCE_MAGNET')
    fallback_bend_dir = os.path.join(fallback_root, 'FEM', 'bend_2material')
    if os.path.exists(fallback_bend_dir):
        PROJECT_ROOT = fallback_root
        BEND_DIR = fallback_bend_dir

if BEND_DIR not in sys.path:
    sys.path.insert(0, BEND_DIR)

import benchmark_from_original as base
import LCE_3D_Plate_Simulation_3point_middle_contact_2020 as original

from abaqusConstants import *


# Thick-bar defaults
original.CONFIG['geometry']['voxel_size'] = 2.0
original.CONFIG['boundary_condition']['type'] = 'left_clamped'
original.CONFIG['temperature']['initial'] = 25.0
original.CONFIG['temperature']['final'] = 80.0
original.CONFIG['mesh']['global_seed'] = 2.0 / 3.0
original.CONFIG['mesh']['thickness_seed'] = 2.0 / 3.0
original.CONFIG['mesh']['z_divisions_per_voxel'] = 3
original.CONFIG['material_encoding']['mode'] = 'benchmark'
original.CONFIG['material_definitions'] = {
    0: {'role': 'void'},
    1: {'role': 'passive'},
    2: {'role': 'lce', 'orientation': {'type': 'angle', 'angle': 0.0}},
    3: {'role': 'lce', 'orientation': {'type': 'angle', 'angle': 45.0}},
    4: {'role': 'lce', 'orientation': {'type': 'angle', 'angle': 90.0}},
    5: {'role': 'lce', 'orientation': {'type': 'angle', 'angle': 135.0}},
}


class ThickBarRunner(base.BenchmarkFromOriginal):
    """Reuse the validated benchmark runner and only override step output."""

    def create_steps(self):
        params = self.simulation_params

        self.m.StaticStep(
            initialInc=params['initial_inc'],
            maxInc=params['max_inc'],
            maxNumInc=params['max_num_inc'],
            minInc=params['min_inc'],
            name='Temperature_Actuation',
            nlgeom=ON,
            previous='Initial',
            timePeriod=params['step_time']
        )

        # These normalized time values correspond to:
        # 35, 45, 55, 65, 75, 80 C under a 25 -> 80 C linear temperature ramp.
        time_points = (0.182, 0.364, 0.545, 0.727, 0.909, 1.0)
        points_tuple = tuple((value,) for value in time_points)
        self.m.TimePoint(name='OutputTimes', points=points_tuple)

        self.m.fieldOutputRequests['F-Output-1'].setValues(
            timePoint='OutputTimes'
        )


def run_thick_bar_case(npy_file_path=None, design_index=0, job_name=None, output_dir=None, no_csv_flag=False):
    """
    Run one thick-bar case.

    Supported invocation forms:
        abaqus cae noGUI=run_thick_bar.py -- <runtime.json>
        abaqus cae noGUI=run_thick_bar.py -- <npy_path> <design_index> <job_name> <output_dir> [no_csv]
    """
    if npy_file_path is None:
        npy_file_path = os.path.join(PROJECT_ROOT, 'thick_bar', 'data', 'pilot_case01_uniform_0deg.npy')

    runtime_job_config = None

    for arg in sys.argv:
        if str(arg).lower().endswith('.json'):
            runtime_job_config = base.load_runtime_job_config(arg)
            base.apply_runtime_config(runtime_job_config)
            npy_file_path = base._to_native_string(runtime_job_config.get('npy_file', npy_file_path))
            design_index = int(runtime_job_config.get('design_index', design_index))
            job_name = base._to_native_string(runtime_job_config.get('job_name', job_name))
            output_dir = base._to_native_string(runtime_job_config.get('output_dir', output_dir))
            no_csv_flag = (not runtime_job_config.get('save_csv', True))
            break

    for i, arg in enumerate(sys.argv):
        arg_lower = str(arg).lower()
        if arg_lower.endswith('.json'):
            continue
        if str(arg).endswith('.npy'):
            npy_file_path = arg
            if i + 1 < len(sys.argv):
                try:
                    design_index = int(sys.argv[i + 1])
                except:
                    pass
            if i + 2 < len(sys.argv):
                job_name = sys.argv[i + 2]
            if output_dir is None:
                output_dir = os.path.join(PROJECT_ROOT, 'thick_bar', 'result')
            if i + 3 < len(sys.argv):
                output_dir = sys.argv[i + 3]
            if i + 4 < len(sys.argv):
                no_csv_flag = (str(sys.argv[i + 4]).lower() == 'no_csv')
            break

    if job_name is None or '\\' in str(job_name) or '/' in str(job_name):
        job_name = 'thick_bar_case_{}'.format(design_index)
    job_name = str(job_name).replace(' ', '_').replace('.', '_').replace('-', '_')[:80]

    nx, ny, nz, design_data = original.read_design_from_npy(npy_file_path, design_index)
    length_x, length_y, length_z = original.compute_geometry_from_design(nx, ny, nz)

    print('Thick bar runner')
    print('  NPY file: {}'.format(npy_file_path))
    print('  Design index: {}'.format(design_index))
    print('  Job name: {}'.format(job_name))
    print('  Geometry: {:.1f}x{:.1f}x{:.1f} mm'.format(length_x, length_y, length_z))
    print('  Voxel size: {:.3f} mm'.format(original.CONFIG['geometry']['voxel_size']))
    print('  Temperature: {:.1f} -> {:.1f} C'.format(
        original.CONFIG['temperature']['initial'],
        original.CONFIG['temperature']['final']
    ))
    print('  Mesh seed: {:.6f} mm'.format(original.CONFIG['mesh']['global_seed']))
    print('  Z divisions per voxel: {}'.format(original.CONFIG['mesh']['z_divisions_per_voxel']))

    model = ThickBarRunner(
        plate_length_x=length_x,
        plate_length_y=length_y,
        length_z=length_z,
        nx=nx, ny=ny, nz=nz,
        design_data=design_data,
        num_cpus=original.CONFIG['simulation']['num_cpus'],
        lce_properties=original.create_default_lce_properties(),
        temp_profile=original.create_default_temp_profile(),
        simulation_params=original.create_default_simulation_params(),
        mesh_params=original.create_default_mesh_params(),
        output_dir=output_dir
    )

    aborted = model.run_simulation(job_name, save_cae=True)
    if not aborted and not no_csv_flag:
        model.export_results_to_csv(
            job_name,
            output_surface='middle',
            target_frame=None,
            csv_dir=os.path.join(output_dir, 'CSV_results')
        )
    return not aborted


if __name__ == '__main__':
    run_thick_bar_case()
