"""Entity and layer readers adapted from U-C4N/Autocad-MCP. See upstream.json."""
from __future__ import annotations
from dataclasses import dataclass, field
import logging
import math

from . import measure, ocs
from .entity_fields import dimension_fields, dimension_props, hatch_loops, hatch_props

log = logging.getLogger(__name__)
_LINEWEIGHT_SPELLING = {-1: "ByLayer", -2: "ByBlock", -3: "Default"}

@dataclass
class EntityInfo:
    handle: str
    type: str  # e.g. "LINE", "CIRCLE", "ARC"
    layer: str
    color: int  # ACI color (256=ByLayer)
    linetype: str
    visible: bool
    properties: dict = field(default_factory=dict)
    #: v1.8.0: the DXF lineweight read off the entity - "ByLayer", "ByBlock",
    #: "Default" (-3, LWDEFAULT, not ByLayer) or "0.25 mm". None when unread.
    lineweight_name: str | None = None

@dataclass
class LayerInfo:
    name: str
    color: int
    linetype: str
    lineweight: float
    is_on: bool
    is_frozen: bool
    is_locked: bool
    is_current: bool

@dataclass
class BlockInfo:
    name: str
    origin: tuple[float, float]
    attribute_count: int
    entity_count: int
    is_xref: bool
    description: str = ""

def lineweight_name(value) -> str | None:
    """``ByLayer`` / ``ByBlock`` / ``Default`` for a sentinel, ``"0.25 mm"`` for 25."""
    if value is None:
        return None
    try:
        code = int(round(float(value)))
    except (TypeError, ValueError):
        return None
    if code in _LINEWEIGHT_SPELLING:
        return _LINEWEIGHT_SPELLING[code]
    return f"{code / 100.0:.2f} mm"

_IDENTITY_EXTRUSION = (0.0, 0.0, 1.0)

_OCS_ENTITY_TYPES = frozenset(
    {
        "CIRCLE",
        "ARC",
        "LWPOLYLINE",
        "TEXT",
        "INSERT",
        "DIMENSION",
        "DIMLINEAR",
        "DIMALIGNED",
        "DIMANGULAR",
        "DIMRADIUS",
        "DIMDIAMETER",
        "DIMORDINATE",
    }
)

def _paper_space_of(ent) -> str | None:
    """The paper layout ``ent`` lives on, or None (model space, a block, no document)."""
    doc = getattr(ent, "doc", None)
    owner = ent.dxf.get("owner")
    if doc is None or not owner:
        return None
    try:
        if owner == doc.modelspace().layout_key:
            return None
        return str(doc.layouts.get_layout_by_key(owner).name)
    except KeyError:  # DXFKeyError: a block definition's member, not a layout
        return None

def _entity_info_dxf(ent, *, detail: bool = False) -> EntityInfo:
    """Convert an ezdxf entity to EntityInfo. Coordinates out are always WCS.

    ``detail=True`` (``entity_get`` - one entity) adds what a list row does not
    pay for: a HATCH's loops, depths and filled area, a DIMENSION's full
    fields (v1.7.0, B16, ``backends/entity_fields.py``).
    """
    handle = ent.dxf.get("handle", "?")
    ent_type = ent.dxftype()
    layer = ent.dxf.get("layer", "0")
    color = ent.dxf.get("color", 256)
    linetype = ent.dxf.get("linetype", "ByLayer")
    visible = ent.dxf.get("invisible", False) is False

    props: dict = {}
    # 1.8-05: an entity on a paper layout names its space (the live engine's
    # creation results do the same); model space is the default, never said.
    space = _paper_space_of(ent)
    if space is not None:
        props["space"] = space

    # T0.4 — everything leaving this function is WCS. CIRCLE/ARC/LWPOLYLINE/TEXT/
    # INSERT and a dimension's text position are stored in the entity's own frame,
    # so a raw read is not where the entity is; `bounding_box` below already
    # reports WCS, which is how the contradiction was found. `flat` distinguishes
    # the two kinds of non-identity frame: a mirrored entity (extrusion -Z) still
    # lies in the WCS XY plane and every field survives translation, while a
    # tilted one projects to something xy cannot describe.
    extrusion = _IDENTITY_EXTRUSION
    try:
        if ent.dxf.is_supported("extrusion"):
            extrusion = tuple(ent.dxf.get("extrusion", _IDENTITY_EXTRUSION))
    except Exception as exc:
        log.debug("reading extrusion for %s: %s", ent_type, exc)
    needs_ocs = ent_type in _OCS_ENTITY_TYPES and not ocs.is_wcs_frame(extrusion)
    flat = ocs.is_flat_frame(extrusion)

    def _v2(v):
        """Convert Vec3/tuple to [x, y] list."""
        return [float(v.x), float(v.y)] if hasattr(v, "x") else [float(v[0]), float(v[1])]

    def _pt(v):
        """A stored point as WCS [x, y] — the only spelling that leaves here."""
        x, y, z = (
            (float(v.x), float(v.y), float(getattr(v, "z", 0.0)))
            if hasattr(v, "x")
            else (float(v[0]), float(v[1]), float(v[2]) if len(v) > 2 else 0.0)
        )
        return ocs.to_wcs_2d(extrusion, x, y, z) if needs_ocs else [x, y]

    try:
        if ent_type == "LINE":
            props["start"] = _v2(ent.dxf.start)
            props["end"] = _v2(ent.dxf.end)
            props["length"] = ent.dxf.start.distance(ent.dxf.end)
        elif ent_type == "CIRCLE":
            props["center"] = _pt(ent.dxf.center)
            # A tilted circle projects to an ellipse (measured: radius 5.0 has a
            # 5.0 x 3.99 WCS-XY footprint), so `radius` has no meaning in the
            # frame this dict is expressed in. Omitting it is silence; reporting
            # it would be a fresh silent wrong number.
            if flat:
                props["radius"] = ent.dxf.radius
        elif ent_type == "ARC":
            props["center"] = _pt(ent.dxf.center)
            if flat:
                props["radius"] = ent.dxf.radius
                props["start_angle"], props["end_angle"] = (
                    ocs.wcs_arc_angles(
                        extrusion,
                        ent.dxf.center,
                        ent.dxf.radius,
                        ent.dxf.start_angle,
                        ent.dxf.end_angle,
                    )
                    if needs_ocs
                    else (ent.dxf.start_angle, ent.dxf.end_angle)
                )
            # Arc length (N3) so entity_select_smart length_range works on ARCs.
            # Computed from the ORIGINAL sweep: length is frame-invariant, and the
            # WCS pair above is swapped for a left-handed frame.
            _sweep = (ent.dxf.end_angle - ent.dxf.start_angle) % 360.0
            props["length"] = ent.dxf.radius * math.radians(_sweep)
        elif ent_type == "LWPOLYLINE":
            # LWPOLYLINE vertices carry no z of their own; the whole polyline
            # sits at dxf.elevation within its frame.
            _elev = float(ent.dxf.get("elevation", 0.0))
            props["points"] = [
                (
                    ocs.to_wcs_2d(extrusion, pt[0], pt[1], _elev)
                    if needs_ocs
                    else [float(pt[0]), float(pt[1])]
                )
                for pt in ent.get_points()
            ]
            props["closed"] = ent.closed
            # `ent.length()` used to be here. LWPolyline has no such method, so
            # the AttributeError went into the debug log below and the key simply
            # never appeared — and a caller shoelacing the xy points above to
            # recover it lost 28.2% of the area on bulged geometry. Both come
            # from the same exact, bulge-aware maths as entity_measure.
            _verts = [(float(x), float(y), float(b)) for x, y, b in ent.get_points(format="xyb")]
            _area, _length = measure.polygon_area_perimeter(_verts, bool(ent.closed))
            props["length"] = round(_length, 6)
            # The bulge of the segment leaving each vertex (DXF convention), so
            # a reader that walks `points` can test against the arc the drawing
            # holds instead of the chord it does not. Parallel to `points`, and
            # in the same frame as them: a mirrored polyline's frame is a
            # reflection, which reverses every arc's sense, so the stored sign
            # next to translated points would describe the arc's mirror image.
            props["bulges"] = [
                ocs.wcs_bulge(extrusion, b) if needs_ocs else b for _x, _y, b in _verts
            ]
            if ent.closed:
                props["area"] = round(_area, 6)
        elif ent_type == "TEXT":
            props["text"] = ent.dxf.text
            props["insertion"] = _pt(ent.dxf.insert)
            props["height"] = ent.dxf.height
            # `rotation` stays in the entity's own frame. A mirrored TEXT is
            # mirror-imaged, and no single scalar angle expresses that — measured
            # 29.999 reported against a true WCS 150.0 — so normalising it would
            # replace one wrong number with another. Named in the
            # `ocs_normalized` capability reason instead.
            props["rotation"] = ent.dxf.get("rotation", 0.0)
        elif ent_type == "MTEXT":
            props["text"] = ent.text
            props["insertion"] = _v2(ent.dxf.insert)
            props["char_height"] = ent.dxf.char_height
            props["rotation"] = ent.dxf.get("rotation", 0.0)
        elif ent_type == "INSERT":
            props["block_name"] = ent.dxf.name
            props["insertion"] = _pt(ent.dxf.insert)
            props["x_scale"] = ent.dxf.xscale if ent.dxf.hasattr("xscale") else 1.0
            props["y_scale"] = ent.dxf.yscale if ent.dxf.hasattr("yscale") else 1.0
            props["rotation_deg"] = ent.dxf.get("rotation", 0.0)
            # MIRROR3D and foreign DXFs store a mirror as extrusion -Z (the
            # stored x unnegated); `insertion` above is already WCS, but the
            # block's content is drawn on the mirror image about it, so a
            # reader that places catalogue ports needs to know.
            # A mirror is a FLAT frame with -Z. A tilted frame whose normal has
            # a negative z is not a mirror (backlog W3-T14-19); it reports
            # `plane_normal` below instead.
            props["mirrored"] = flat and float(extrusion[2]) < 0
            # The drawn symbol alone. ``bounding_box`` below takes the ATTRIBs
            # with it, so a TAG above a valve pushes the box past the body and
            # a line ending on the body's real edge reads as *inside* it.
            # `virtual_entities` already applies the INSERT transform, so this
            # is WCS; the key is omitted when the block draws nothing.
            try:
                from ezdxf import bbox as _bbox

                _gb = _bbox.extents(
                    e for e in ent.virtual_entities() if e.dxftype() not in ("ATTRIB", "ATTDEF")
                )
                if _gb.has_data:
                    props["geometry_bbox"] = {
                        "min": [float(_gb.extmin.x), float(_gb.extmin.y)],
                        "max": [float(_gb.extmax.x), float(_gb.extmax.y)],
                    }
            except Exception as exc:
                log.debug("geometry bbox failed for INSERT %s: %s", ent.dxf.name, exc)
        elif ent_type == "ELLIPSE":
            props["center"] = _v2(ent.dxf.center)
            props["major_axis"] = _v2(ent.dxf.major_axis)
            props["ratio"] = ent.dxf.ratio
        elif ent_type == "SPLINE":
            if ent.dxf.hasattr("fit_points"):
                props["fit_point_count"] = len(list(ent.fit_points))
            props["degree"] = ent.dxf.degree
        elif ent_type == "HATCH":
            if detail and flat:
                style = int(ent.dxf.get("hatch_style", 0) or 0)
                props.update(hatch_props(hatch_loops(ent), style))
            elif detail:
                props["plane_normal"] = ocs.plane_normal(extrusion)
        elif ent_type in (
            "DIMENSION",
            "DIMLINEAR",
            "DIMALIGNED",
            "DIMANGULAR",
            "DIMRADIUS",
            "DIMDIAMETER",
            "DIMORDINATE",
        ):
            props["dim_type"] = ent_type
            # Reference points for dim_overlap critique. ezdxf dimensions carry
            # a definition point and (usually) the text midpoint.
            try:
                # defpoint is DXF group code 10 and WCS already — ezdxf's
                # Dimension.transform partitions exactly here, sending defpoint
                # through the raw matrix and only text_midpoint through the OCS.
                # Translating it would corrupt a correct field.
                props["defpoint"] = _v2(ent.dxf.defpoint)
            except Exception:
                pass
            try:
                tm = ent.dxf.get("text_midpoint", None)
                if tm is not None:
                    props["text_position"] = _pt(tm)  # group code 11 — OCS
            except Exception:
                pass
            if detail:
                props["dimension"] = dimension_props(dimension_fields(ent))
    except Exception as exc:
        log.debug("extracting entity properties for %s: %s", ent_type, exc)

    if needs_ocs and not flat:
        # The frame cannot be flattened into xy without losing information, so
        # say which plane the entity is in rather than leaving the omissions
        # above unexplained.
        props["plane_normal"] = ocs.plane_normal(extrusion)

    # bounding_box parity with the COM backend (same {min,max} shape) so clients
    # reading properties["bounding_box"] work on both engines (N5).
    try:
        from ezdxf import bbox as _bbox

        _bb = _bbox.extents([ent])
        if _bb.has_data:
            props["bounding_box"] = {
                "min": [float(_bb.extmin.x), float(_bb.extmin.y)],
                "max": [float(_bb.extmax.x), float(_bb.extmax.y)],
            }
    except Exception as exc:
        log.debug("bbox extents failed for %s: %s", ent_type, exc)

    return EntityInfo(
        handle=str(handle),
        type=ent_type,
        layer=layer,
        color=color,
        linetype=linetype,
        visible=visible,
        properties=props,
        lineweight_name=(
            lineweight_name(ent.dxf.get("lineweight", -1))
            if ent.dxf.is_supported("lineweight")
            else None
        ),
    )

def _layer_info_dxf(layer_obj, current_name: str) -> LayerInfo:
    lw = layer_obj.dxf.get("lineweight", -3)
    return LayerInfo(
        name=layer_obj.dxf.name,
        color=abs(layer_obj.dxf.get("color", 7)),
        linetype=layer_obj.dxf.get("linetype", "Continuous"),
        lineweight=float(lw),
        is_on=not layer_obj.is_off(),
        is_frozen=layer_obj.is_frozen(),
        is_locked=layer_obj.is_locked(),
        is_current=(layer_obj.dxf.name == current_name),
    )
