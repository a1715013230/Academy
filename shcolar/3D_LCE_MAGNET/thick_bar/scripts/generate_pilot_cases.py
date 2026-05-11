# -*- coding: utf-8 -*-
"""
Generate the 10 pilot thick-bar designs defined in thick_bar_design_plan.md.

Design array convention:
    shape = (30, 3, 3)
    index = design[ix, iy, iz]

Material codes:
    0 = void
    1 = passive
    2 = LCE 0 deg
    3 = LCE 45 deg
    4 = LCE 90 deg
    5 = LCE 135 deg
"""

import os
import numpy as np


ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA_DIR = os.path.join(ROOT_DIR, 'data')


def make_design(nx=30, ny=3, nz=3):
    """Return one zero-initialized thick-bar design array."""
    return np.zeros((nx, ny, nz), dtype=np.int32)


def build_pilot_cases():
    """Build all 10 pilot cases exactly as specified in the design plan."""
    cases = {}

    # Case 1: uniform 0 deg
    d = make_design()
    d[:, :, :] = 2
    cases['pilot_case01_uniform_0deg'] = d

    # Case 2: bending, top 0 / mid 0 / bottom 90
    d = make_design()
    d[:, :, 2] = 2
    d[:, :, 1] = 2
    d[:, :, 0] = 4
    cases['pilot_case02_bend_top0_bot90'] = d

    # Case 3: bending with passive core
    d = make_design()
    d[:, :, 2] = 2
    d[:, :, 1] = 1
    d[:, :, 0] = 4
    cases['pilot_case03_bend_passive_core'] = d

    # Case 4: pure twist
    d = make_design()
    d[:, :, 2] = 3
    d[:, :, 1] = 1
    d[:, :, 0] = 5
    cases['pilot_case04_twist_45_135'] = d

    # Case 5: bend-twist coupling
    d = make_design()
    d[:, :, 2] = 2
    d[:, :, 1] = 3
    d[:, :, 0] = 4
    cases['pilot_case05_bend_twist_coupled'] = d

    # Case 6: S-shape bending
    d = make_design()
    d[:15, :, 2] = 2
    d[:15, :, 1] = 1
    d[:15, :, 0] = 4
    d[15:, :, 2] = 4
    d[15:, :, 1] = 1
    d[15:, :, 0] = 2
    cases['pilot_case06_s_shape'] = d

    # Case 7: void-guided local bending
    d = make_design()
    d[:, :, :] = 2
    d[13:17, :, 1] = 0
    d[13:17, :, 2] = 2
    d[13:17, :, 0] = 4
    cases['pilot_case07_void_local_bend'] = d

    # Case 8: graded orientation along the bar length
    d = make_design()
    d[:10, :, 2] = 2
    d[10:20, :, 2] = 3
    d[20:, :, 2] = 4
    d[:, :, 1] = 1
    d[:, :, 0] = 4
    cases['pilot_case08_graded_orientation'] = d

    # Case 9: width-direction antisymmetric twist
    d = make_design()
    d[:, 0, 2] = 3
    d[:, 1, 2] = 1
    d[:, 2, 2] = 5
    d[:, :, 1] = 1
    d[:, 0, 0] = 5
    d[:, 1, 0] = 1
    d[:, 2, 0] = 3
    cases['pilot_case09_width_antisymmetric'] = d

    # Case 10: twist with distributed voids in the passive core
    d = make_design()
    d[:, :, 2] = 3
    d[:, :, 1] = 1
    d[:, :, 0] = 5
    for ix in [5, 10, 15, 20, 25]:
        d[ix, 1, 1] = 0
    cases['pilot_case10_void_twist'] = d

    return cases


def save_cases(output_dir=None):
    """Save all pilot cases to .npy files and return a summary list."""
    if output_dir is None:
        output_dir = DATA_DIR

    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    summary = []
    cases = build_pilot_cases()
    for case_name, design in cases.items():
        save_path = os.path.join(output_dir, case_name + '.npy')
        np.save(save_path, design)
        summary.append((case_name, design.shape, int(design.min()), int(design.max())))
        print("Saved {} -> {}".format(case_name, save_path))

    return summary


if __name__ == '__main__':
    save_cases()
