# -*- coding: utf-8 -*-
"""
Run targeted Voxelyze diagnostics for the current LCE patch.

The goal is not parameter tuning. Each test isolates one failure mode:
1. homogeneous director-X block: checks bond-level thermal eigenstrain projection
2. Case-2 bilayer rerun: classifies the current Abaqus mismatch
3. convergence trace: checks whether the explicit solver is still vibrating
4. active/passive interface block: checks obvious interface spacing artifacts
"""

import csv
import math
import os
import shutil
import subprocess
import re


ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PROJECT_ROOT = os.path.abspath(os.path.join(ROOT_DIR, '..'))
VOX_MAIN_DIR = os.path.join(
    PROJECT_ROOT, 'FEM', 'data_driven_magnetic_soft_material_design',
    '_voxcad', 'voxelyzeMain'
)
OUT_ROOT = os.path.join(ROOT_DIR, 'result', 'voxelyze_diagnostics')
ABAQUS_CASE2_CSV = os.path.join(
    PROJECT_ROOT, 'archive', 'phase0_feasibility', 'abaqus_benchmark',
    'demo_case2_benchmark_from_original', 'case2_abaqus_centers.csv'
)

VOXEL_SIZE_M = 0.001
VOXEL_SIZE_MM = 1.0
ALPHA_PARALLEL = -0.004182
ALPHA_PERP = 0.002091


def ensure_dir(path):
    if not os.path.exists(path):
        os.makedirs(path)


def to_wsl(path):
    drive = path[0].lower()
    rest = path[2:].replace('\\', '/')
    return '/mnt/{}/{}'.format(drive, rest.lstrip('/'))


def material_xml(mat_id, name, elastic_mod, poisson, density, cte=0.0, color=(1, 0, 0)):
    r, g, b = color
    return [
        '      <Material ID="{}">'.format(mat_id),
        '        <MatType>0</MatType><Name>{}</Name>'.format(name),
        '        <Display><Red>{}</Red><Green>{}</Green><Blue>{}</Blue><Alpha>1</Alpha></Display>'.format(r, g, b),
        '        <Mechanical>',
        '          <MatModel>0</MatModel>',
        '          <Elastic_Mod>{}</Elastic_Mod>'.format(elastic_mod),
        '          <Plastic_Mod>0</Plastic_Mod><Yield_Stress>0</Yield_Stress>',
        '          <FailModel>0</FailModel><Fail_Stress>0</Fail_Stress><Fail_Strain>0</Fail_Strain>',
        '          <Density>{}</Density>'.format(density),
        '          <Poissons_Ratio>{}</Poissons_Ratio>'.format(poisson),
        '          <CTE>{}</CTE>'.format(cte),
        '          <uStatic>0</uStatic><uDynamic>0</uDynamic>',
        '        </Mechanical>',
        '        <Magnetic><M_per_vol>0</M_per_vol></Magnetic>',
        '      </Material>',
    ]


def write_vxa(case_dir, name, nx, ny, nz, material_grid, temp_amplitude,
              bc_mode='free', stop_value=5000, save_energy=True,
              active_poisson=0.35, active_elastic=2.01e6):
    vox_dir = os.path.join(case_dir, 'voxelyzeFiles')
    fit_dir = os.path.join(case_dir, 'fitnessFiles')
    ensure_dir(vox_dir)
    ensure_dir(fit_dir)
    fit_xml = os.path.join(fit_dir, name + '.xml').replace('\\', '/')
    vxa_path = os.path.join(vox_dir, name + '.vxa')

    lines = []
    add = lines.append
    add('<?xml version="1.0" encoding="ISO-8859-1"?>')
    add('<VXA Version="1.0">')
    add('  <Simulator>')
    add('    <Integration><Integrator>0</Integrator><DtFrac>0.9</DtFrac></Integration>')
    add('    <Damping><BondDampingZ>1</BondDampingZ><ColDampingZ>0.01</ColDampingZ><SlowDampingZ>0.01</SlowDampingZ></Damping>')
    add('    <Collisions><SelfColEnabled>0</SelfColEnabled><ColSystem>3</ColSystem><CollisionHorizon>2</CollisionHorizon></Collisions>')
    add('    <Features><FluidDampEnabled>0</FluidDampEnabled><PoissonKickBackEnabled>0</PoissonKickBackEnabled><VolumeEffectsEnabled>0</VolumeEffectsEnabled><EnforceLatticeEnabled>0</EnforceLatticeEnabled></Features>')
    add('    <StopCondition><StopConditionType>0</StopConditionType><StopConditionValue>{}</StopConditionValue></StopCondition>'.format(stop_value))
    add('    <GA><FitnessFileName>{}</FitnessFileName><WriteFitnessFile>true</WriteFitnessFile></GA>'.format(fit_xml))
    add('    <MinTempFact>0.1</MinTempFact><MaxTempFactChange>0.00015</MaxTempFactChange><MaxStiffnessChange>0.00015</MaxStiffnessChange><MinElasticMod>1e3</MinElasticMod><MaxElasticMod>1e9</MaxElasticMod>')
    add('  </Simulator>')
    add('  <Environment>')
    if bc_mode == 'case2_3point':
        # Match the previous Abaqus/Voxelyze Case-2 comparison: three tiny
        # regions remove rigid-body motion without clamping a full face.
        add('    <Boundary_Conditions>')
        add('      <NumBCs>3</NumBCs>')
        add_bc_region(lines, x=0, y=0, z=0, dof_fixed=7)
        add_bc_region(lines, x=0.99, y=0, z=0, dof_fixed=6)
        add_bc_region(lines, x=0, y=0.99, z=0, dof_fixed=4)
        add('    </Boundary_Conditions>')
    else:
        add('    <Boundary_Conditions><NumBCs>0</NumBCs></Boundary_Conditions>')
    add('    <Gravity><GravEnabled>0</GravEnabled><GravAcc>-9.81</GravAcc><FloorEnabled>0</FloorEnabled></Gravity>')
    add('    <Thermal><TempEnabled>1</TempEnabled><TempAmplitude>{}</TempAmplitude><TempBase>25</TempBase><VaryTempEnabled>0</VaryTempEnabled><TempPeriod>1</TempPeriod></Thermal>'.format(temp_amplitude))
    add('  </Environment>')
    add('  <VXC Version="0.93">')
    add('    <Lattice><Lattice_Dim>{}</Lattice_Dim><X_Dim_Adj>1</X_Dim_Adj><Y_Dim_Adj>1</Y_Dim_Adj><Z_Dim_Adj>1</Z_Dim_Adj><X_Line_Offset>0</X_Line_Offset><Y_Line_Offset>0</Y_Line_Offset><X_Layer_Offset>0</X_Layer_Offset><Y_Layer_Offset>0</Y_Layer_Offset></Lattice>'.format(VOXEL_SIZE_M))
    add('    <Voxel><Vox_Name>BOX</Vox_Name><X_Squeeze>1</X_Squeeze><Y_Squeeze>1</Y_Squeeze><Z_Squeeze>1</Z_Squeeze></Voxel>')
    add('    <Palette>')
    lines.extend(material_xml(1, 'LCE_EQ', active_elastic, active_poisson, 1.0e6, 0.0, (1, 0, 0)))
    lines.extend(material_xml(2, 'PASSIVE', 0.854e6, 0.495, 1.0e6, 0.0, (0.3, 0.3, 1)))
    add('    </Palette>')
    add('    <Structure Compression="ASCII_READABLE">')
    add('      <X_Voxels>{}</X_Voxels><Y_Voxels>{}</Y_Voxels><Z_Voxels>{}</Z_Voxels>'.format(nx, ny, nz))
    add('      <Data>')
    for iz in range(nz):
        layer = []
        for iy in range(ny):
            for ix in range(nx):
                layer.append(str(material_grid[(ix, iy, iz)]))
        add('        <Layer><![CDATA[{}]]></Layer>'.format(''.join(layer)))
    add('      </Data>')
    add('    </Structure>')
    add('  </VXC>')
    add('</VXA>')

    with open(vxa_path, 'w') as handle:
        handle.write('\n'.join(lines))
    return vxa_path


def add_bc_region(lines, x, y, z, dof_fixed):
    add = lines.append
    add('      <FRegion>')
    add('        <PrimType>0</PrimType>')
    add('        <X>{}</X><Y>{}</Y><Z>{}</Z>'.format(x, y, z))
    add('        <dX>0.01</dX><dY>0.01</dY><dZ>0.01</dZ>')
    add('        <Radius>0</Radius>')
    add('        <R>0.4</R><G>0.6</G><B>0.4</B><alpha>1</alpha>')
    add('        <DofFixed>{}</DofFixed>'.format(dof_fixed))
    add('        <ForceX>0</ForceX><ForceY>0</ForceY><ForceZ>0</ForceZ>')
    add('        <TorqueX>0</TorqueX><TorqueY>0</TorqueY><TorqueZ>0</TorqueZ>')
    add('        <DisplaceX>0</DisplaceX><DisplaceY>0</DisplaceY><DisplaceZ>0</DisplaceZ>')
    add('        <AngDisplaceX>0</AngDisplaceX><AngDisplaceY>0</AngDisplaceY><AngDisplaceZ>0</AngDisplaceZ>')
    add('      </FRegion>')


def write_m_xml(case_dir, name, nx, ny, nz, director_grid, save_energy=True, history=False):
    vox_dir = os.path.join(case_dir, 'voxelyzeFiles')
    path = os.path.join(vox_dir, name + '_M.xml')
    lines = []
    add = lines.append
    add('<?xml version="1.0" encoding="ISO-8859-1"?>')
    add('<VoxelMProfile Version="1.0">')
    add('<ControllerType>quasi-static</ControllerType><StaticBMag>0</StaticBMag><MperVol>0</MperVol><KinEThreshold>1e-15</KinEThreshold><IsMagForceOn>0</IsMagForceOn>')
    add('<SavePosition>1</SavePosition><SaveOrientation>0</SaveOrientation><SaveVelocity>0</SaveVelocity><SaveAngVel>0</SaveAngVel>')
    add('<SaveStrainEnergy>{}</SaveStrainEnergy><SaveKineticEnergy>{}</SaveKineticEnergy><SavePressure>0</SavePressure><SaveForce>0</SaveForce>'.format(1 if save_energy else 0, 1 if save_energy else 0))
    add('<CaseMaxCOMZPos>0</CaseMaxCOMZPos><CaseMaxMinPosZ>0</CaseMaxMinPosZ><Is3D>1</Is3D><IsRecordVideo>0</IsRecordVideo><IsCreateHistory>{}</IsCreateHistory><HistoryBW>200</HistoryBW><VideoBW>0</VideoBW>'.format(1 if history else 0))
    add('<VoxelMagnetizations>')
    vox_num = 0
    for iz in range(nz):
        for iy in range(ny):
            for ix in range(nx):
                mx, my, mz = director_grid[(ix, iy, iz)]
                add('<VoxelNum{}>'.format(vox_num))
                add('<VoxelMpervol>0</VoxelMpervol>')
                add('<VoxelMx>{}</VoxelMx>'.format(mx))
                add('<VoxelMy>{}</VoxelMy>'.format(my))
                add('<VoxelMz>{}</VoxelMz>'.format(mz))
                add('</VoxelNum{}>'.format(vox_num))
                vox_num += 1
    add('</VoxelMagnetizations></VoxelMProfile>')
    with open(path, 'w') as handle:
        handle.write('\n'.join(lines))
    return path


def run_voxelyze(vxa_path, diagonal_enabled=0, diag_scale=1.0, timeout_seconds=180, extra_env=None):
    exports = 'export VOX_ENABLE_DIAGONAL={}; export VOX_DIAG_SCALE={}; '.format(diagonal_enabled, diag_scale)
    if extra_env:
        for key, value in extra_env.items():
            # Values used by the benchmark scripts are numeric. Keep the export
            # simple so it remains compatible with Abaqus/Python 2 style tooling.
            exports += 'export {}={}; '.format(key, value)
    # Guard every Voxelyze run: some diagonal-stiffness settings enter very slow
    # relaxation and otherwise block the whole sweep. GNU timeout returns 124.
    cmd = '{}cd "{}" && timeout {}s ./voxelyze -f "{}" -p >/tmp/vox_diag_run.log 2>&1; code=$?; cat /tmp/vox_diag_run.log; exit $code'.format(
        exports, to_wsl(VOX_MAIN_DIR), int(timeout_seconds), to_wsl(vxa_path)
    )
    try:
        result = subprocess.run(
            ['wsl', '-d', 'Ubuntu', 'bash', '-lc', cmd],
            capture_output=True,
            text=True,
            timeout=timeout_seconds + 30,
        )
    except subprocess.TimeoutExpired as exc:
        output = ''
        if exc.stdout:
            output += exc.stdout
        if exc.stderr:
            output += exc.stderr
        output += '\nPython subprocess timeout after {} seconds\n'.format(timeout_seconds + 30)
        return 124, output
    return result.returncode, result.stdout + result.stderr


def parse_positions(xml_path):
    positions = {}
    current = None
    if not os.path.exists(xml_path):
        return positions
    with open(xml_path, 'r') as handle:
        for line in handle:
            s = line.strip()
            if '<Voxel num: >' in s:
                current = int(s.split('>')[1].split('<')[0])
                positions[current] = [0.0, 0.0, 0.0]
            elif '<Voxel x: >' in s and current is not None:
                positions[current][0] = float(s.split('>')[1].split('<')[0])
            elif '<Voxel y: >' in s and current is not None:
                positions[current][1] = float(s.split('>')[1].split('<')[0])
            elif '<Voxel z: >' in s and current is not None:
                positions[current][2] = float(s.split('>')[1].split('<')[0])
    return positions


def parse_energy_from_xml(xml_path):
    strain = []
    kinetic = []
    if not os.path.exists(xml_path):
        return strain, kinetic
    with open(xml_path, 'r') as handle:
        for line in handle:
            s = line.strip()
            if '<Voxel StrainEnergy: >' in s:
                strain.append(float(s.split('>')[1].split('<')[0]))
            elif '<Voxel KineticEnergy: >' in s:
                kinetic.append(float(s.split('>')[1].split('<')[0]))
    return strain, kinetic


def parse_log_energy(log_text):
    kin = []
    strain = []
    for line in log_text.splitlines():
        if 'Total Kin. Energy:' in line:
            try:
                kin.append(float(line.split(':')[-1].strip()))
            except ValueError:
                pass
        elif 'Strain Energy:' in line:
            try:
                strain.append(float(line.split(':')[-1].strip()))
            except ValueError:
                pass
    return kin, strain


def voxel_id(ix, iy, iz, nx, ny):
    return iz * nx * ny + iy * nx + ix


def axis_spacing_strains(positions, nx, ny, nz):
    def avg_coord_for(axis, index):
        vals = []
        for iz in range(nz):
            for iy in range(ny):
                for ix in range(nx):
                    if (axis == 0 and ix == index) or (axis == 1 and iy == index) or (axis == 2 and iz == index):
                        pos = positions.get(voxel_id(ix, iy, iz, nx, ny))
                        if pos is not None:
                            vals.append(pos[axis])
        return sum(vals) / float(len(vals)) if vals else None

    result = {}
    dims = [nx, ny, nz]
    names = ['x', 'y', 'z']
    for axis, dim in enumerate(dims):
        if dim <= 1:
            result[names[axis]] = None
            continue
        lo = avg_coord_for(axis, 0)
        hi = avg_coord_for(axis, dim - 1)
        if lo is None or hi is None:
            result[names[axis]] = None
        else:
            result[names[axis]] = (hi - lo) / ((dim - 1) * VOXEL_SIZE_M) - 1.0
    return result


def load_abaqus_case2():
    rows = {}
    with open(ABAQUS_CASE2_CSV, 'r') as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            key = (int(row['ix']), int(row['iy']), int(row['iz']))
            rows[key] = {
                'ux': float(row['ux']),
                'uy': float(row['uy']),
                'uz': float(row['uz']),
                'x_final': float(row['x_final']),
                'y_final': float(row['y_final']),
                'z_final': float(row['z_final']),
            }
    return rows


def compare_case2_to_abaqus(positions, nx=6, ny=6, nz=2):
    aba = load_abaqus_case2()
    sq = 0.0
    sq_mag = 0.0
    rel = []
    count = 0
    for iz in range(nz):
        for iy in range(ny):
            for ix in range(nx):
                pos = positions.get(voxel_id(ix, iy, iz, nx, ny))
                if pos is None:
                    continue
                x0 = (ix + 0.5) * VOXEL_SIZE_MM
                y0 = (iy + 0.5) * VOXEL_SIZE_MM
                z0 = (iz + 0.5) * VOXEL_SIZE_MM
                vox_u = [pos[0] * 1000.0 - x0, pos[1] * 1000.0 - y0, pos[2] * 1000.0 - z0]
                ab = aba[(ix, iy, iz)]
                ab_u = [ab['ux'], ab['uy'], ab['uz']]
                diff = [vox_u[i] - ab_u[i] for i in range(3)]
                sq += sum(d * d for d in diff)
                ab_mag = math.sqrt(sum(a * a for a in ab_u))
                diff_mag = math.sqrt(sum(d * d for d in diff))
                sq_mag += diff_mag * diff_mag
                if ab_mag > 1.0e-12:
                    rel.append(diff_mag / ab_mag)
                count += 1
    rmse = math.sqrt(sq / float(count)) if count else None
    mean_rel = sum(rel) / float(len(rel)) if rel else None
    return {'count': count, 'coord_rmse_mm': rmse, 'mean_relative_error': mean_rel}


def layer_spacing_x(positions, nx, ny, nz):
    means = []
    for ix in range(nx):
        vals = []
        for iz in range(nz):
            for iy in range(ny):
                pos = positions.get(voxel_id(ix, iy, iz, nx, ny))
                if pos is not None:
                    vals.append(pos[0])
        means.append(sum(vals) / float(len(vals)))
    return [(means[i + 1] - means[i]) / VOXEL_SIZE_M - 1.0 for i in range(nx - 1)]


def make_grid(nx, ny, nz, material_func, director_func):
    mat = {}
    direc = {}
    for iz in range(nz):
        for iy in range(ny):
            for ix in range(nx):
                key = (ix, iy, iz)
                mat[key] = material_func(ix, iy, iz)
                direc[key] = director_func(ix, iy, iz)
    return mat, direc


def run_case(name, nx, ny, nz, material_func, director_func, temp_amplitude,
             diagonal_enabled=0, diag_scale=1.0, stop_value=5000, history=False,
             bc_mode='free', active_poisson=0.35, active_elastic=2.01e6,
             timeout_seconds=180, extra_env=None):
    case_dir = os.path.join(OUT_ROOT, name)
    if os.path.exists(case_dir):
        shutil.rmtree(case_dir)
    ensure_dir(case_dir)
    mat, direc = make_grid(nx, ny, nz, material_func, director_func)
    vxa = write_vxa(case_dir, name, nx, ny, nz, mat, temp_amplitude,
                    bc_mode=bc_mode, stop_value=stop_value,
                    active_poisson=active_poisson,
                    active_elastic=active_elastic)
    write_m_xml(case_dir, name, nx, ny, nz, direc, save_energy=True, history=history)
    print('running {}'.format(name))
    code, log = run_voxelyze(
        vxa,
        diagonal_enabled=diagonal_enabled,
        diag_scale=diag_scale,
        timeout_seconds=timeout_seconds,
        extra_env=extra_env,
    )
    with open(os.path.join(case_dir, name + '_run.log'), 'w') as handle:
        handle.write(log)
    xml_path = os.path.join(case_dir, 'fitnessFiles', name + '.xml')
    return {
        'name': name,
        'dir': case_dir,
        'return_code': code,
        'xml_path': xml_path,
        'positions': parse_positions(xml_path),
        'xml_energy': parse_energy_from_xml(xml_path),
        'log_energy': parse_log_energy(log),
    }


def write_summary(path, lines):
    with open(path, 'w') as handle:
        handle.write('\n'.join(lines) + '\n')


def main():
    ensure_dir(OUT_ROOT)
    lines = []
    lines.append('# Voxelyze diagnostic summary')
    lines.append('')

    # Step 1: homogeneous active director-X block. This test isolates whether
    # the axial thermal eigenstrain projection produces the expected free strain.
    homogeneous = run_case(
        'step1_homogeneous_x_4x4x4',
        4, 4, 4,
        lambda ix, iy, iz: 1,
        lambda ix, iy, iz: (1, 0, 0),
        temp_amplitude=55.0,
        diagonal_enabled=0,
        stop_value=8000,
        history=False
    )
    strains = axis_spacing_strains(homogeneous['positions'], 4, 4, 4)
    expected = {
        'x': ALPHA_PARALLEL * 55.0,
        'y': ALPHA_PERP * 55.0,
        'z': ALPHA_PERP * 55.0,
    }
    lines.append('## Step 1 homogeneous director-X block')
    lines.append('return_code: {}'.format(homogeneous['return_code']))
    for axis in ['x', 'y', 'z']:
        obs = strains[axis]
        exp = expected[axis]
        err = None if obs is None else obs - exp
        lines.append('{}_strain_observed: {}'.format(axis, obs))
        lines.append('{}_strain_expected: {}'.format(axis, exp))
        lines.append('{}_strain_error: {}'.format(axis, err))
    lines.append('')

    # Step 2: rerun the original 0/90 bilayer diagnostic against the archived
    # Abaqus reference. This classifies whether the current failure is mostly
    # qualitative or a magnitude mismatch.
    case2 = run_case(
        'step2_case2_bilayer_6x6x2',
        6, 6, 2,
        lambda ix, iy, iz: 1,
        lambda ix, iy, iz: (0, 1, 0) if iz == 0 else (1, 0, 0),
        temp_amplitude=25.0,
        diagonal_enabled=0,
        stop_value=5000,
        history=False,
        bc_mode='case2_3point'
    )
    case2_cmp = compare_case2_to_abaqus(case2['positions'])
    lines.append('## Step 2 bilayer Case 2 vs Abaqus')
    lines.append('return_code: {}'.format(case2['return_code']))
    lines.append('common_voxels: {}'.format(case2_cmp['count']))
    lines.append('coord_rmse_mm: {}'.format(case2_cmp['coord_rmse_mm']))
    lines.append('mean_relative_error: {}'.format(case2_cmp['mean_relative_error']))
    if case2_cmp['coord_rmse_mm'] is not None:
        if case2_cmp['coord_rmse_mm'] > 0.2:
            lines.append('classification: B/D, qualitative run completed but Abaqus mismatch is large')
        else:
            lines.append('classification: near Abaqus magnitude for this coarse diagnostic')
    lines.append('')

    # Step 3: convergence check from the run log and final XML energy tags.
    kin_log, strain_log = case2['log_energy']
    strain_xml, kin_xml = case2['xml_energy']
    lines.append('## Step 3 convergence diagnostics')
    lines.append('log_kinetic_samples: {}'.format(len(kin_log)))
    lines.append('log_strain_samples: {}'.format(len(strain_log)))
    lines.append('final_log_kinetic: {}'.format(kin_log[-1] if kin_log else None))
    lines.append('final_log_strain_probe: {}'.format(strain_log[-1] if strain_log else None))
    lines.append('xml_kinetic_sum: {}'.format(sum(kin_xml) if kin_xml else None))
    lines.append('xml_strain_energy_max: {}'.format(max(strain_xml) if strain_xml else None))
    lines.append('xml_strain_energy_sum: {}'.format(sum(strain_xml) if strain_xml else None))
    lines.append('')

    # Step 4: active/passive interface block. We inspect layer-to-layer spacing
    # in x. Negative or extreme interface spacing would indicate an assembly
    # artifact rather than a calibrated material mismatch.
    interface = run_case(
        'step4_active_passive_interface_4x4x4',
        4, 4, 4,
        lambda ix, iy, iz: 1 if ix < 2 else 2,
        lambda ix, iy, iz: (1, 0, 0) if ix < 2 else (0, 0, 0),
        temp_amplitude=55.0,
        diagonal_enabled=0,
        stop_value=8000,
        history=False
    )
    spacing = layer_spacing_x(interface['positions'], 4, 4, 4)
    lines.append('## Step 4 active/passive interface')
    lines.append('return_code: {}'.format(interface['return_code']))
    lines.append('x_spacing_strains_between_layers: {}'.format(spacing))
    if spacing:
        lines.append('active_pair_x_strain: {}'.format(spacing[0]))
        lines.append('interface_pair_x_strain: {}'.format(spacing[1]))
        lines.append('passive_pair_x_strain: {}'.format(spacing[2]))
    lines.append('')

    # Step 5: matched Poisson scan. This tests the direct claim that pushing
    # the scalar lattice Poisson ratio toward Abaqus' 0.495 reduces the Case-2
    # mismatch. All other settings are held fixed and diagonal bonds are off.
    lines.append('## Step 5 matched Poisson scan on Case 2')
    lines.append('poisson,coord_rmse_mm,mean_relative_error,return_code')
    for poisson in [0.35, 0.40, 0.45, 0.47, 0.49, 0.495]:
        pname = 'step5_case2_nu_{:03d}'.format(int(round(poisson * 1000)))
        scan = run_case(
            pname,
            6, 6, 2,
            lambda ix, iy, iz: 1,
            lambda ix, iy, iz: (0, 1, 0) if iz == 0 else (1, 0, 0),
            temp_amplitude=25.0,
            diagonal_enabled=0,
            stop_value=5000,
            history=False,
            bc_mode='case2_3point',
            active_poisson=poisson
        )
        cmp_row = compare_case2_to_abaqus(scan['positions'])
        lines.append('{},{},{},{}'.format(
            poisson,
            cmp_row['coord_rmse_mm'],
            cmp_row['mean_relative_error'],
            scan['return_code']
        ))
    lines.append('')

    summary = os.path.join(OUT_ROOT, 'diagnostic_summary.md')
    write_summary(summary, lines)
    print('Wrote {}'.format(summary))


if __name__ == '__main__':
    main()
