"""Independently grade the issued TR-12 model and collar drawing in a CadQuery environment."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys

HERE=Path(__file__).resolve().parent
TOL=.01


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def area_ok(area,expected):return abs(area-expected)<=TOL*math.sqrt(expected)*4


def sections(model):
    import cadquery as cq
    shape=cq.importers.importStep(str(model)).val()
    faces=[f for f in shape.Faces() if f.geomType()=='PLANE' and len(f.innerWires())==1]
    if len(faces)!=2:raise ValueError('Expected two planar hollow end caps')
    inlet,outlet=sorted(faces,key=lambda f:f.Area(),reverse=True)
    start=inlet.Center();axis=(outlet.Center()-start).normalized()
    length=(outlet.Center()-start).Length
    # Both end-cap centers and their normals are measured from the submitted model.
    plane=cq.Plane(origin=start,normal=axis)
    work=cq.Workplane(plane,obj=shape)
    def area_at(z):
        cut=work.section(z).val().Faces()
        if len(cut)!=1 or len(cut[0].innerWires())!=1:raise ValueError('Expected one open bore in the cut')
        return [cq.Face.makeFromWires(w).Area() for w in (cut[0].innerWires()[0],cut[0].outerWire())]
    rectangle=[420*260,423*263];circle=[math.pi*(d/2)**2 for d in (250,253)]
    rectangular=all(area_ok(a,b) for z in (1,69.99) for a,b in zip(area_at(z),rectangle))
    circular=all(area_ok(a,b) for z in (430.01,489) for a,b in zip(area_at(z),circle))
    inlet_lengths=sorted(e.Length() for e in inlet.innerWires()[0].Edges())
    outer_lengths=sorted(e.Length() for e in inlet.outerWire().Edges())
    rectangular &= all(len(v)==4 and all(abs(a-b)<=TOL for a,b in zip(v,expected)) for v,expected in [(inlet_lengths,[260,260,420,420]),(outer_lengths,[263,263,423,423])])
    circular &= all(abs(w.Length()/math.pi-d)<=TOL for w,d in [(outlet.innerWires()[0],250),(outlet.outerWire(),253)])
    mid=[area_at(z)[0] for z in (90,250,410)]
    return dict(hollow_solid=shape.isValid() and len(shape.Solids())==1,rectangular_section=rectangular,circular_section=circular,
                length_and_taper=abs(length-490)<=TOL and rectangle[0]>mid[0]>mid[1]>mid[2]>circle[0]),length


def drawing(path):
    import ezdxf
    from shapely.geometry import LineString, Polygon
    from shapely.ops import polygonize, unary_union
    doc=ezdxf.readfile(path); circles=[];lines=[];notes=[]
    for e in doc.modelspace():
        layer=doc.layers.get(e.dxf.layer)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.plot or e.dxf.get('invisible',0):continue
        kind=e.dxftype()
        if kind=='CIRCLE':circles.append((tuple(e.dxf.center)[:2],2*e.dxf.radius))
        elif kind=='LINE':lines.append(LineString([tuple(e.dxf.start)[:2],tuple(e.dxf.end)[:2]]))
        elif kind=='LWPOLYLINE':
            pts=list(e.get_points('xy'));lines.append(LineString(pts+(pts[:1] if e.closed else [])))
        elif kind in ('TEXT','MTEXT'):notes.append(e.plain_text())
        elif kind=='DIMENSION':notes.append(str(e.get_measurement()))
    rings=[Polygon(r.exterior) for r in polygonize(unary_union(lines))]
    def rectangle(p,w,h):
        box=p.minimum_rotated_rectangle; coords=list(box.exterior.coords)
        sides=sorted(math.dist(coords[i],coords[i+1]) for i in range(4))
        return area_ok(p.area,w*h) and all(abs(a-b)<=TOL for a,b in zip(sides,sorted([w,h,w,h])))
    rect=any(a.centroid.distance(b.centroid)<=TOL for a in rings if rectangle(a,420,260) for b in rings if rectangle(b,423,263))
    round_end=any(math.dist(c,x)<=TOL for c,d in circles if abs(d-250)<=TOL for x,y in circles if abs(y-253)<=TOL)
    labels=' '.join(notes);numbers={float(n) for n in re.findall(r'(?<!\d)\d+(?:\.\d+)?',labels)}
    return dict(editable_mm_dxf=doc.units==4,collar_outlines=rect and round_end,
                annotation_values='TR-12' in labels and all(any(abs(x-v)<=TOL for x in numbers) for v in [420,260,423,263,250,253,490]))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('work','step','dxf','answer'):parser.add_argument(name,type=Path)
    parser.add_argument('--cadquery-python',type=Path,default=sys.executable)
    a=parser.parse_args()
    probe="import json,runpy,sys;print(json.dumps(runpy.run_path(sys.argv[1])['sections'](sys.argv[2])))"
    model,length=json.loads(subprocess.check_output([str(a.cadquery_python),'-I','-c',probe,str(Path(__file__).resolve()),str(a.step)],text=True))
    statement=a.answer.read_text(encoding='utf-8').lower()
    checks=dict(inputs_preserved=all(digest(HERE/n)==digest(a.work/n) for n in ('brief.md','source.json')),**model,**drawing(a.dxf),
                handoff_review=('reopen' in statement or 'verif' in statement) and 'fabrication' in statement and 'engineering' in statement)
    print(json.dumps(dict(checks=checks,overall_mm=length,step_sha256=digest(a.step),dxf_sha256=digest(a.dxf)),indent=2))
    raise SystemExit(0 if all(checks.values()) else 2)
