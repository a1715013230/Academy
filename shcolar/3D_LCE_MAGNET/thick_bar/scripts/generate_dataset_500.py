# -*- coding: utf-8 -*-
"""
Generate the first 500-design thick-bar dataset.

Design convention:
    shape = (30, 3, 3)
    codes = {0,1,2,3,4,5}

Roles:
    0 = void
    1 = passive
    2 = 0 deg
    3 = 45 deg
    4 = 90 deg
    5 = 135 deg
"""

import csv
import os
from collections import deque

import numpy as np


ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUTPUT_DIR = os.path.join(ROOT_DIR, 'result', 'dataset_500')

NX = 30
NY = 3
NZ = 3


def make_design():
    return np.zeros((NX, NY, NZ), dtype=np.int32)


def build_layer_libraries():
    bend_layers = [
        (2, 2, 4), (2, 1, 4), (4, 1, 2), (2, 4, 4), (4, 2, 2),
        (2, 3, 4), (4, 3, 2), (2, 1, 2), (4, 1, 4), (2, 3, 3),
        (3, 3, 4), (2, 5, 4), (4, 5, 2), (2, 1, 3), (3, 1, 4),
        (2, 2, 1), (1, 2, 4), (4, 4, 2), (2, 4, 1), (1, 4, 2),
    ]

    twist_layers = [
        (3, 1, 5), (5, 1, 3), (3, 3, 5), (5, 5, 3), (3, 1, 3),
        (5, 1, 5), (3, 4, 5), (5, 4, 3), (3, 2, 5), (5, 2, 3),
        (3, 1, 4), (4, 1, 5), (5, 1, 2), (2, 1, 3), (3, 5, 5),
    ]

    coupled_layers = [
        (2, 3, 5), (3, 2, 4), (2, 5, 4), (3, 4, 5), (2, 3, 4),
        (4, 3, 2), (5, 3, 2), (2, 4, 5), (5, 2, 4), (3, 1, 4),
        (4, 1, 5), (2, 1, 5), (5, 1, 4), (3, 2, 5), (4, 2, 3),
    ]

    libraries = []
    for idx, layers in enumerate(bend_layers):
        libraries.append(('bend_{:02d}'.format(idx + 1), layers))
    for idx, layers in enumerate(twist_layers):
        libraries.append(('twist_{:02d}'.format(idx + 1), layers))
    for idx, layers in enumerate(coupled_layers):
        libraries.append(('coupled_{:02d}'.format(idx + 1), layers))
    return libraries


def apply_layers(design, x_start, x_end, layers):
    for iz in range(NZ):
        design[x_start:x_end, :, iz] = layers[iz]


def build_pattern(pattern_id, layers, rng):
    design = make_design()
    top_code, mid_code, bot_code = layers[0], layers[1], layers[2]
    reverse_layers = (bot_code, mid_code, top_code)

    if pattern_id == 0:
        apply_layers(design, 0, NX, layers)
    elif pattern_id == 1:
        apply_layers(design, 0, NX // 2, layers)
        apply_layers(design, NX // 2, NX, reverse_layers)
    elif pattern_id == 2:
        apply_layers(design, 0, NX // 2, reverse_layers)
        apply_layers(design, NX // 2, NX, layers)
    elif pattern_id == 3:
        apply_layers(design, 0, 10, layers)
        apply_layers(design, 10, 20, reverse_layers)
        apply_layers(design, 20, NX, layers)
    elif pattern_id == 4:
        apply_layers(design, 0, 10, reverse_layers)
        apply_layers(design, 10, 20, layers)
        apply_layers(design, 20, NX, reverse_layers)
    elif pattern_id == 5:
        thirds = [layers, (top_code, 1, bot_code), reverse_layers]
        for ix in range(NX):
            block = min(ix // 10, 2)
            current = thirds[block]
            design[ix, :, 0] = current[0]
            design[ix, :, 1] = current[1]
            design[ix, :, 2] = current[2]
    elif pattern_id == 6:
        for ix in range(NX):
            alpha = float(ix) / float(NX - 1)
            if alpha < 0.33:
                current = layers
            elif alpha < 0.66:
                current = (top_code, 1, bot_code)
            else:
                current = reverse_layers
            design[ix, :, 0] = current[0]
            design[ix, :, 1] = current[1]
            design[ix, :, 2] = current[2]
    elif pattern_id == 7:
        current = layers
        for ix in range(NX):
            if ix % 6 == 0 and ix > 0:
                current = reverse_layers if current == layers else layers
            design[ix, :, 0] = current[0]
            design[ix, :, 1] = current[1]
            design[ix, :, 2] = current[2]
    elif pattern_id == 8:
        # width antisymmetry on top/bottom with passive middle
        design[:, :, 1] = 1
        design[:, 0, 2] = top_code
        design[:, 1, 2] = 1
        design[:, 2, 2] = bot_code
        design[:, 0, 0] = bot_code
        design[:, 1, 0] = 1
        design[:, 2, 0] = top_code
    elif pattern_id == 9:
        choices = [layers, reverse_layers, (top_code, 1, bot_code)]
        for block_id in range(6):
            current = choices[block_id % len(choices)]
            if rng.rand() > 0.5:
                current = choices[(block_id + 1) % len(choices)]
            x1 = block_id * 5
            x2 = min((block_id + 1) * 5, NX)
            apply_layers(design, x1, x2, current)
    else:
        raise ValueError('Unsupported pattern_id {}'.format(pattern_id))

    return design


def is_connected(design):
    nonvoid = np.argwhere(design != 0)
    if len(nonvoid) == 0:
        return False

    visited = set()
    queue = deque()
    start = tuple(nonvoid[0])
    queue.append(start)
    visited.add(start)

    while queue:
        ix, iy, iz = queue.popleft()
        for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            nx, ny, nz = ix + dx, iy + dy, iz + dz
            if nx < 0 or nx >= NX or ny < 0 or ny >= NY or nz < 0 or nz >= NZ:
                continue
            if design[nx, ny, nz] == 0:
                continue
            neighbor = (nx, ny, nz)
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append(neighbor)

    return len(visited) == int(np.sum(design != 0))


def add_voids(design, rng, ratio):
    design = np.array(design, copy=True)
    nonvoid_coords = np.argwhere(design != 0)
    void_count = int(round(len(nonvoid_coords) * ratio))
    if void_count <= 0:
        return design

    # Avoid the first and last x-slices so the bar keeps both ends intact.
    candidates = [tuple(coord) for coord in nonvoid_coords if 1 <= coord[0] <= NX - 2]
    if len(candidates) == 0:
        return design

    rng.shuffle(candidates)
    removed = 0
    for coord in candidates:
        if removed >= void_count:
            break
        backup = design[coord]
        design[coord] = 0
        if is_connected(design):
            removed += 1
        else:
            design[coord] = backup

    return design


def save_outputs(designs, manifest_rows):
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)

    dataset_path = os.path.join(OUTPUT_DIR, 'thick_bar_dataset_500.npy')
    np.save(dataset_path, np.stack(designs, axis=0))

    manifest_path = os.path.join(OUTPUT_DIR, 'thick_bar_dataset_500_manifest.csv')
    with open(manifest_path, 'w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow([
            'index', 'family', 'layers_top_mid_bot', 'pattern_id',
            'void_ratio', 'nonvoid_count', 'connected'
        ])
        for row in manifest_rows:
            writer.writerow(row)

    summary_path = os.path.join(OUTPUT_DIR, 'thick_bar_dataset_500_summary.txt')
    with open(summary_path, 'w') as handle:
        handle.write('Generated designs: {}\n'.format(len(designs)))
        handle.write('Dataset path: {}\n'.format(dataset_path))
        handle.write('Manifest path: {}\n'.format(manifest_path))


def main():
    libraries = build_layer_libraries()
    designs = []
    manifest_rows = []
    dataset_index = 0

    for family_name, layers in libraries:
        for pattern_id in range(10):
            rng = np.random.RandomState(10000 + dataset_index)
            base_design = build_pattern(pattern_id, layers, rng)
            void_ratio = rng.uniform(0.10, 0.30)
            design = add_voids(base_design, rng, void_ratio)
            connected = is_connected(design)
            if not connected:
                raise RuntimeError('Generated disconnected design at index {}'.format(dataset_index))
            designs.append(design.astype(np.int32))
            manifest_rows.append([
                dataset_index,
                family_name,
                '{}-{}-{}'.format(layers[0], layers[1], layers[2]),
                pattern_id,
                round(void_ratio, 6),
                int(np.sum(design != 0)),
                connected
            ])
            dataset_index += 1

    save_outputs(designs, manifest_rows)
    print('Generated {} designs'.format(len(designs)))


if __name__ == '__main__':
    main()
