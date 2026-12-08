"""Measure straight service crossings in a vertical wall's own coordinate frame."""
from dataclasses import dataclass
import math

import ifcopenshell.geom
import ifcopenshell.util.placement as placement
import ifcopenshell.util.shape as shape
import numpy as np

from .box_geometry import box_mesh
from .circular_geometry import configure
from .solid_clash import from_mesh


def geometry_model(model):
    """Give 0.8.5's metre converter a single project context on a private mesh copy."""
    libraries = model.by_type('IfcProjectLibrary')
    if not libraries:
        return model
    import ifcopenshell.api.project
    geometry = ifcopenshell.file.from_string(model.to_string())
    for library in geometry.by_type('IfcProjectLibrary'):
        for rel in list(library.Declares):
            ifcopenshell.api.project.unassign_declaration(geometry, definitions=list(rel.RelatedDefinitions),
                                                          relating_context=library)
        geometry.remove(library)
    return geometry


def pose(product, unit):
    if not product.ObjectPlacement or not product.ObjectPlacement.is_a('IfcLocalPlacement'):
        raise ValueError(f'{product.GlobalId} needs a local placement')
    matrix = placement.get_local_placement(product.ObjectPlacement)
    matrix[:3, 3] *= unit
    if not np.allclose(matrix[:3, :3].T @ matrix[:3, :3], np.eye(3), atol=1e-8, rtol=0):
        raise ValueError(f'{product.GlobalId} has a non-rigid placement')
    return matrix


def mesh_in_frame(product, frame, *, gross=False):
    settings = ifcopenshell.geom.settings()
    configure(settings)
    settings.set('context-identifiers', ['Body'])
    settings.set('use-world-coords', True)
    settings.set('disable-opening-subtractions', gross)
    native = ifcopenshell.geom.create_shape(settings, product)
    vertices = (shape.get_vertices(native.geometry) - frame[:3, 3]) @ frame[:3, :3]
    return vertices, shape.get_faces(native.geometry).copy()


@dataclass
class Wall:
    element: object
    frame: np.ndarray
    size: np.ndarray
    material: object

    @classmethod
    def read(cls, element, unit, *, geometry_element=None):
        if not element.is_a('IfcWall'):
            raise ValueError('The requested host must be an IfcWall')
        frame = pose(element, unit)
        if not np.allclose(frame[:3, 2], [0, 0, 1], atol=1e-8, rtol=0):
            raise ValueError('A vertical wall with local Z upwards is required')
        native = geometry_element if geometry_element is not None else element
        lower, size, _ = box_mesh(*mesh_in_frame(native, frame, gross=True))
        frame[:3, 3] += frame[:3, :3] @ lower
        return cls(element, frame, size, from_mesh(mesh_in_frame(native, frame)))

    def elevation_rings(self):
        section = self.material.rotate([-90, 0, 0]).slice(-self.size[1] / 2)
        return section.simplify(1e-7).to_polygons()


def single_extrusion(product):
    reps = [r for r in getattr(product.Representation, 'Representations', ())
            if r.RepresentationIdentifier == 'Body']
    if len(reps) != 1 or len(reps[0].Items) != 1 or not reps[0].Items[0].is_a('IfcExtrudedAreaSolid'):
        raise ValueError(f'{product.GlobalId} needs one direct straight swept Body')
    return reps[0].Items[0], reps[0].ContextOfItems


def local_axes(axis_placement, unit):
    result = placement.get_axis2placement(axis_placement) if axis_placement else np.eye(4)
    result[:3, 3] *= unit
    return result


@dataclass(frozen=True)
class Section:
    kind: str
    x: float
    z: float
    width: float
    height: float
    y_min: float
    y_max: float

    @property
    def area(self):
        return math.pi * (self.width / 2)**2 if self.kind == 'circle' else self.width * self.height


def section_in_wall(product, wall, unit):
    """Use the swept profile, including both its own placement and its solid placement."""
    solid, _ = single_extrusion(product)
    if solid.is_a() != 'IfcExtrudedAreaSolid':
        raise ValueError('A constant swept profile is required')
    profile = solid.SweptArea
    basis = np.linalg.inv(wall.frame) @ pose(product, unit) @ local_axes(solid.Position, unit)
    direction = np.asarray(solid.ExtrudedDirection.DirectionRatios)
    direction = basis[:3, :3] @ (direction / np.linalg.norm(direction))
    if not np.allclose(abs(direction), [0, 1, 0], atol=1e-8, rtol=0):
        raise ValueError('The extrusion must pass normally through the wall')
    if profile.is_a() not in ('IfcCircleProfileDef', 'IfcCircleHollowProfileDef',
                              'IfcRectangleProfileDef', 'IfcRectangleHollowProfileDef'):
        raise ValueError('A rectangular or circular outer profile is required')
    axes = basis @ local_axes(profile.Position, unit)
    if not np.allclose(abs(axes[:3, 2]), [0, 1, 0], atol=1e-8, rtol=0):
        raise ValueError('The section plane must be parallel to the wall face')
    if profile.is_a('IfcCircleProfileDef'):
        width = height = 2 * profile.Radius * unit
        kind = 'circle'
    else:
        direction_x = abs(axes[:3, 0])
        if np.allclose(direction_x, [1, 0, 0], atol=1e-8, rtol=0):
            width, height = profile.XDim * unit, profile.YDim * unit
        elif np.allclose(direction_x, [0, 0, 1], atol=1e-8, rtol=0):
            width, height = profile.YDim * unit, profile.XDim * unit
        else:
            raise ValueError('Rectangular section edges must align with the wall elevation axes')
        kind = 'rectangle'
    x, y, z = axes[:3, 3]
    ends = sorted([y, y + direction[1] * solid.Depth * unit])
    if not all(math.isfinite(v) for v in (x, z, width, height, *ends)) or min(width, height) <= 0:
        raise ValueError('A finite positive service section is required')
    return Section(kind, x, z, width, height, *ends)


def reservation(service, wall, unit, kind, gap):
    if not (service.is_a('IfcPipeSegment') or service.is_a('IfcDuctSegment')):
        raise ValueError('The crossing must be a straight pipe or duct segment')
    source = section_in_wall(service, wall, unit)
    if source.y_min >= -1e-7 or source.y_max <= wall.size[1] + 1e-7:
        raise ValueError('The service must extend beyond both wall faces')
    if kind == 'circle' and source.kind != 'circle':
        raise ValueError('A circular opening requires a circular service')
    width, height = source.width + 2*gap, source.height + 2*gap
    if min(source.x-width/2, wall.size[0]-source.x-width/2,
           source.z-height/2, wall.size[2]-source.z-height/2) <= 1e-7:
        raise ValueError('The requested aperture reaches the edge of the wall')
    # Extra cutter depth is modelling tolerance outside the two wall faces.
    return Section(kind, source.x, source.z, width, height, -.01, wall.size[1]+.01)


def verify_cut(wall, after, opening, service, expected, unit, gap):
    actual = section_in_wall(opening, wall, unit)
    if actual.kind != expected.kind or not np.allclose(
        [actual.x, actual.z, actual.width, actual.height],
        [expected.x, expected.z, expected.width, expected.height], atol=1e-7, rtol=0
    ) or actual.y_min > 0 or actual.y_max < wall.size[1]:
        raise ValueError('The saved opening differs from the required position, size or depth')
    cutter = from_mesh(mesh_in_frame(opening, wall.frame))
    body = from_mesh(mesh_in_frame(service, wall.frame))
    target = actual.area * wall.size[1]
    removed = (wall.material ^ cutter).volume()
    # Both meshes use the pinned chord/angle settings. Compare their material
    # with the analytic cross section as an independent through-depth check.
    if not math.isclose(removed, target, rel_tol=.0005, abs_tol=1e-11):
        raise ValueError('Opening does not cut the full volume of original wall material')
    remaining = (after ^ cutter).volume()
    if remaining > target * .0005 or (after ^ body).volume() > 1e-11:
        raise ValueError('Wall material remains in the saved aperture or service')
    measured = after.min_gap(body, gap + .002)
    if not math.isclose(measured, gap, abs_tol=min(.0001, gap*.01)):
        raise ValueError('Measured wall-to-service clearance differs from the requested gap')
    return cutter, dict(removed_m3=removed, residual_m3=remaining, measured_clearance_mm=measured*1000)
