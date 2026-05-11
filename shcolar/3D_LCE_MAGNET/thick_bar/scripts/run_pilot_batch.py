# -*- coding: utf-8 -*-
"""
Batch-run the 10 thick-bar pilot cases.

Usage:
    abaqus cae noGUI=run_pilot_batch.py
"""

import os
import sys

from run_thick_bar import run_thick_bar_case


if '__file__' in globals():
    THIS_FILE = __file__
else:
    THIS_FILE = sys.argv[0]

SCRIPT_DIR = os.path.dirname(os.path.abspath(THIS_FILE))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, '..'))
DATA_DIR = os.path.join(ROOT_DIR, 'data')
RESULT_DIR = os.path.join(ROOT_DIR, 'result', 'pilot_10cases')


PILOT_CASES = [
    'pilot_case01_uniform_0deg',
    'pilot_case02_bend_top0_bot90',
    'pilot_case03_bend_passive_core',
    'pilot_case04_twist_45_135',
    'pilot_case05_bend_twist_coupled',
    'pilot_case06_s_shape',
    'pilot_case07_void_local_bend',
    'pilot_case08_graded_orientation',
    'pilot_case09_width_antisymmetric',
    'pilot_case10_void_twist',
]


def main():
    if not os.path.exists(RESULT_DIR):
        os.makedirs(RESULT_DIR)

    for case_name in PILOT_CASES:
        npy_path = os.path.join(DATA_DIR, case_name + '.npy')
        output_dir = os.path.join(RESULT_DIR, case_name)
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

        print('=' * 70)
        print('Running {}'.format(case_name))
        print('=' * 70)

        run_thick_bar_case(
            npy_file_path=npy_path,
            design_index=0,
            job_name=case_name,
            output_dir=output_dir,
            no_csv_flag=True
        )


if __name__ == '__main__':
    main()
