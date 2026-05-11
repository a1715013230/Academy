# -*- coding: utf-8 -*-
"""
System-Python YAML launcher for the thick-bar Abaqus runner.

Usage:
    python run_thick_bar_from_yaml.py <base.yml> <case.yml>
"""

import json
import os
import subprocess
import sys
import time

import yaml


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, '..'))
RUNNER_PATH = os.path.join(SCRIPT_DIR, 'run_thick_bar.py')


def deep_update(target, src):
    for key, value in src.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            deep_update(target[key], value)
        else:
            target[key] = value


def load_yaml(path):
    with open(path, 'r') as handle:
        return yaml.safe_load(handle)


def ensure_dir(path):
    if not os.path.exists(path):
        os.makedirs(path)


def build_runtime_json(base_cfg, case_cfg):
    merged = {}
    deep_update(merged, base_cfg)
    deep_update(merged, case_cfg)

    runtime = {
        'npy_file': merged['design']['npy_path'],
        'design_index': int(merged['design'].get('design_index', 0)),
        'job_name': merged['job']['name'],
        'output_dir': merged['job']['output_dir'],
        'save_csv': bool(merged['job'].get('save_csv', False)),
        'material_encoding': {'mode': 'benchmark'},
        'material_definitions': merged['material_definitions'],
        'config_overrides': {
            'geometry': {
                'voxel_size': float(merged['geometry']['voxel_size'])
            },
            'temperature': {
                'initial': float(merged['temperature']['initial']),
                'final': float(merged['temperature']['final']),
                'step_time': float(merged['temperature'].get('step_time', 1.0))
            },
            'mesh': {
                'global_seed': float(merged['geometry']['voxel_size']) / float(merged['mesh']['elements_per_voxel'][0]),
                'thickness_seed': float(merged['geometry']['voxel_size']) / float(merged['mesh']['elements_per_voxel'][2]),
                'z_divisions_per_voxel': int(merged['mesh']['elements_per_voxel'][2])
            },
            'boundary_condition': {
                'type': merged['boundary_condition']['type']
            },
            'simulation': {
                'num_cpus': int(merged['simulation'].get('num_cpus', 1))
            },
            'contact': {
                'enable_contact': bool(merged['contact'].get('enable_contact', False))
            }
        }
    }
    return merged, runtime


def main():
    if len(sys.argv) < 3:
        raise SystemExit('Usage: python run_thick_bar_from_yaml.py <base.yml> <case.yml>')

    base_yaml = os.path.abspath(sys.argv[1])
    case_yaml = os.path.abspath(sys.argv[2])
    base_cfg = load_yaml(base_yaml)
    case_cfg = load_yaml(case_yaml)
    merged_cfg, runtime = build_runtime_json(base_cfg, case_cfg)

    output_dir = merged_cfg['job']['output_dir']
    ensure_dir(output_dir)
    runtime_json_path = os.path.join(output_dir, 'runtime_config.json')
    with open(runtime_json_path, 'w') as handle:
        json.dump(runtime, handle, indent=2)

    command = [
        'cmd.exe', '/c', 'abaqus',
        'cae',
        'noGUI={}'.format(RUNNER_PATH),
        '--',
        runtime_json_path
    ]

    start_time = time.time()
    return_code = subprocess.call(command, cwd=os.path.join(os.getcwd()))
    elapsed = time.time() - start_time

    summary_path = os.path.join(output_dir, 'yaml_launch_summary.json')
    with open(summary_path, 'w') as handle:
        json.dump({
            'base_yaml': base_yaml,
            'case_yaml': case_yaml,
            'runtime_json': runtime_json_path,
            'return_code': int(return_code),
            'elapsed_seconds': float(elapsed)
        }, handle, indent=2)

    print('return_code={}'.format(return_code))
    print('elapsed_seconds={:.2f}'.format(elapsed))


if __name__ == '__main__':
    main()
