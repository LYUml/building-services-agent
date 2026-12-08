"""Create a synthetic coordination issue with a rotated wall and two crossing services."""
import argparse
import csv
import math
from pathlib import Path

import ifcopenshell.api as api
import numpy as np


def make_example(directory, *, millimetres=True, rotation=31, origin=(12.4, -8.5, 3.25),
                 length=6., stations=(1.53, 4.12), heights=(2.14, 1.46),
                 sizes=(.54, .32, .18), gaps=(30, 25)):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    model = api.run('project.create_file', version='IFC4')

    def create(kind, name, **attrs):
        return api.run('root.create_entity', model, ifc_class=kind, name=name, **attrs)

    project = create('IfcProject', 'Coordination example')
    unit = api.run('unit.add_si_unit', model, unit_type='LENGTHUNIT',
                   prefix='MILLI' if millimetres else None)
    api.run('unit.assign_unit', model, units=[unit])
    context = api.run('context.add_context', model, context_type='Model')
    body = api.run('context.add_context', model, context_type='Model',
                   context_identifier='Body', target_view='MODEL_VIEW', parent=context)
    building = create('IfcBuilding', 'Coordination block')
    storey = create('IfcBuildingStorey', 'Plant level')
    api.run('aggregate.assign_object', model, relating_object=project, products=[building])
    api.run('aggregate.assign_object', model, relating_object=building, products=[storey])
    angle = math.radians(rotation)
    frame = np.eye(4)
    frame[:2, :2] = [[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]]
    frame[:3, 3] = origin
    api.run('geometry.edit_object_placement', model, product=storey, matrix=frame)

    def place(product, representation, local):
        api.run('spatial.assign_container', model, products=[product], relating_structure=storey)
        api.run('geometry.assign_representation', model, product=product, representation=representation)
        api.run('geometry.edit_object_placement', model, product=product, matrix=frame @ local)

    wall = create('IfcWall', 'Plant partition')
    place(wall, api.run('geometry.add_wall_representation', model, context=body,
                        length=length, height=3.12, thickness=.23), np.eye(4))
    # An existing unfilled architectural opening must survive a services revision.
    existing = create('IfcOpeningElement', 'Existing vent', predefined_type='OPENING')
    rep = api.run('geometry.add_wall_representation', model, context=body,
                  length=.30, height=.24, thickness=.33)
    api.run('geometry.assign_representation', model, product=existing, representation=rep)
    vent = np.eye(4)
    vent[:3, 3] = [.28, -.05, .92]
    api.run('geometry.edit_object_placement', model, product=existing, matrix=frame @ vent)
    api.run('feature.add_feature', model, feature=existing, element=wall)

    conversion = 1000 if millimetres else 1
    width, height, diameter = sizes
    profiles = [
        model.create_entity('IfcRectangleHollowProfileDef', ProfileType='AREA',
                            XDim=width*conversion, YDim=height*conversion, WallThickness=.003*conversion),
        model.create_entity('IfcCircleHollowProfileDef', ProfileType='AREA',
                            Radius=diameter*conversion/2, WallThickness=.004*conversion),
    ]
    rows = []
    for i, (kind, shape) in enumerate([('IfcDuctSegment', 'rectangle'), ('IfcPipeSegment', 'circle')]):
        service = create(kind, ['Supply duct', 'Water pipe'][i])
        run = np.eye(4)
        run[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
        run[:3, 3] = [stations[i], 1.6, heights[i]]
        place(service, api.run('geometry.add_profile_representation', model, context=body,
                               profile=profiles[i], depth=3.0), run)
        rows.append([f'BW-{i+1:02d}', wall.GlobalId, service.GlobalId, shape, gaps[i],
                     'Synthetic coordination brief, clearance per side of the modelled outer body'])
    model.write(str(directory / 'source.ifc'))
    with (directory / 'requests.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['mark', 'wall_guid', 'service_guid', 'shape', 'clearance_mm', 'basis'])
        writer.writerows(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    make_example(parser.parse_args().directory)
