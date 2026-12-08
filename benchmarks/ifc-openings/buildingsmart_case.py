"""Add one declared synthetic service to a fresh copy of the public IFC4 wall/window sample."""
import argparse
import csv
import hashlib
from pathlib import Path

import ifcopenshell
import ifcopenshell.api as api
import ifcopenshell.util.element
import numpy as np

SOURCE = '73b0e45d931d5dc13bfee5fdc7bd80f796526445458b2de74c4168d209097832'


def prepare(original, out):
    if hashlib.sha256(original.read_bytes()).hexdigest() != SOURCE:
        raise ValueError('Use the pinned buildingSMART IFC4 wall-with-opening-and-window file')
    model = ifcopenshell.open(original)
    wall = model.by_guid('3ZYW59sxj8lei475l7EhLU')
    context = next(r.ContextOfItems for r in wall.Representation.Representations if r.RepresentationIdentifier == 'Body')
    pipe = api.run('root.create_entity', model, ifc_class='IfcPipeSegment', name='Coordination test pipe')
    # Project units are mm. This service, its size and the clearance are test inputs.
    profile = model.create_entity('IfcCircleHollowProfileDef', ProfileType='AREA', Radius=80., WallThickness=4.)
    rep = api.run('geometry.add_profile_representation', model, context=context, profile=profile, depth=1.4)
    api.run('geometry.assign_representation', model, product=pipe, representation=rep)
    api.run('spatial.assign_container', model, products=[pipe], relating_structure=ifcopenshell.util.element.get_container(wall))
    transform = np.array([[1,0,0,2.55], [0,0,-1,.85], [0,1,0,1.12], [0,0,0,1.]])
    api.run('geometry.edit_object_placement', model, product=pipe, matrix=transform)
    out.mkdir(parents=True, exist_ok=False)
    model.write(str(out/'source.ifc'))
    with (out/'requests.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['mark','wall_guid','service_guid','shape','clearance_mm','basis'])
        writer.writerow(['BW-P1',wall.GlobalId,pipe.GlobalId,'circle',20,'Synthetic coordination test clearance per side'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    prepare(args.original, args.out)
