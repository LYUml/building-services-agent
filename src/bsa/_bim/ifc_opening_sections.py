"""Check a saved opening issue with the independent web-ifc WASM mesher."""
import argparse
import json
import math
from pathlib import Path
import subprocess

import numpy as np
from shapely import build_area
from shapely.geometry import LineString, MultiLineString, Point, box
from shapely.ops import unary_union

from bsa.ifc_openings import issue_paths, load_issue
from bsa.source_refs import file_hash
from bsa import workspace


def web_coords(v):
    # web-ifc exposes a right-handed Y-up model frame in metres.
    return [float(v[0]), float(v[2]), float(-v[1])]


def section_polygon(cut, wall):
    points = np.array(cut['lines']).reshape(-1, 3)
    world = points[:, [0, 2, 1]].copy()
    world[:, 1] *= -1
    local = (world-wall.frame[:3,3]) @ wall.frame[:3,:3]
    lines = local[:,[0,2]].round(6).reshape(-1,2,2)
    section = build_area(unary_union(MultiLineString([LineString(pair) for pair in lines])))
    if section.is_empty or not section.is_valid or section.geom_type not in ('Polygon','MultiPolygon'):
        raise ValueError('web-ifc section segments do not form wall material')
    return section


def check(source, requests, issue, node='node', tolerance_mm=None, *, runtime=None):
    if type(tolerance_mm) not in (int, float) or not math.isfinite(tolerance_mm) or tolerance_mm <= 0:
        raise ValueError('An explicit finite positive numerical tolerance is required')
    source, requests, issue = issue_paths(source, requests, issue)
    revised = issue/'revised.ifc'
    request_hash = file_hash(requests)
    _, walls, crossings, _ = load_issue(source, requests)
    planes = []
    for guid, wall in walls.items():
        for fraction in (.01,.50,.99):
            normal = wall.frame[:3,1]
            origin = wall.frame[:3,3] + normal*wall.size[1]*fraction
            planes.append(dict(host=guid, fraction=fraction, normal=web_coords(normal), point=web_coords(origin)))
    managed = workspace.ROOT / '.bsa/web-ifc'
    runtime = Path(runtime or (managed if managed.is_dir() else workspace.ROOT/'adapters/web-ifc')).resolve()
    if node == 'node' and (runtime / 'node/node.exe').is_file():
        node = str(runtime / 'node/node.exe')
    if not (runtime/'node_modules/web-ifc/web-ifc-node.wasm').is_file():
        raise ValueError('Run the Windows HVAC Setup profile or supply a pinned web-ifc runtime')
    process = subprocess.run([node, str(Path(__file__).with_name('wall-sections.cjs')), str(source), str(revised), str(runtime)],
                             input=json.dumps(planes), text=True, capture_output=True, timeout=180)
    if process.returncode:
        raise ValueError('web-ifc readback failed: '+process.stderr.strip())
    read = json.loads(process.stdout)
    before, after = read['before'], read['after']
    if (file_hash(source),file_hash(revised),file_hash(requests)) != (before['sha256'],after['sha256'],request_hash):
        raise ValueError('Issue inputs changed during independent readback')
    expected_voids = before['voids'] | {c.guid: c.row['wall_guid'] for c in crossings}
    if after['voids'] != expected_voids:
        raise ValueError('Independent IFC reader found different opening hosts or identities')
    records = []
    tol = tolerance_mm/1000
    for plane, original, saved in zip(planes, before['sections'], after['sections'], strict=True):
        wall = walls[plane['host']]
        previous = section_polygon(original, wall)
        actual = section_polygon(saved, wall)
        holes = []
        distances = {}
        for c in (entry for entry in crossings if entry.wall is wall):
            s = c.section
            hole = (Point(s.x,s.z).buffer(s.width/2, quad_segs=180) if s.kind=='circle'
                    else box(s.x-s.width/2,s.z-s.height/2,s.x+s.width/2,s.z+s.height/2))
            if not previous.covers(hole):
                raise ValueError('Independent original wall lacks material at '+c.row['mark'])
            parts = actual.geoms if actual.geom_type=='MultiPolygon' else [actual]
            errors = [hole.exterior.hausdorff_distance(ring) for poly in parts for ring in poly.interiors]
            distances[c.row['mark']] = 1000*min(errors, default=math.inf)
            holes.append(hole)
        cuts = unary_union(holes)
        expected = previous.difference(cuts)
        difference = actual.symmetric_difference(expected).area
        if max(distances.values()) > tolerance_mm or difference > cuts.length*tol:
            raise ValueError('Independent wall section differs at '+str(plane))
        records.append(dict(host_guid=plane['host'], depth_fraction=plane['fraction'],
                            before_loops=original['closed_loops'], after_loops=saved['closed_loops'],
                            removed_section_m2=previous.area-actual.area, expected_section_m2=cuts.area,
                            material_difference_m2=difference, contour_error_mm=distances))
    return dict(engine='web-ifc', version=read['version'], input_sha256=before['sha256'],
                issue_sha256=after['sha256'], requests_sha256=request_hash, tolerance_mm=tolerance_mm,
                original_voids_preserved=True, sections=records, section_checks_pass=True, design_accepted=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('requests', type=Path)
    parser.add_argument('issue', type=Path)
    parser.add_argument('--node', default='node', help='Host Node executable')
    parser.add_argument('--tolerance-mm', type=float, required=True)
    args = parser.parse_args()
    print(json.dumps(check(**vars(args)), indent=2))


if __name__ == '__main__':
    main()
