"""Build and check a rectangle-to-round fitting detail from the reopened CadQuery STEP."""
import json
import math
from pathlib import Path
import shutil
import subprocess
import uuid

from . import cadquery_rect_round, workspace
from .source_refs import file_hash


def measure_step(path, row):
    import cadquery as cq
    solid = cq.importers.importStep(str(path)).val()
    if not solid.isValid() or len(solid.Solids()) != 1:
        raise ValueError('Expected one valid hollow STEP solid')
    w, h, d, offset, taper, entry, exit_length = [1000*row[k] for k in cadquery_rect_round.DIMENSIONS]
    measurements = {}
    for name, station, width, height in [('inlet', -entry/2, w, h), ('outlet', taper+exit_length/2, d, d)]:
        faces = cq.Workplane('XY', obj=solid).section(station).val().Faces()
        if len(faces) != 1 or len(faces[0].innerWires()) != 1:
            raise ValueError('Both collar sections must have a single open bore')
        inner, outer = faces[0].innerWires()[0], faces[0].outerWire()
        for kind, wire, width_mm, height_mm in [('bore', inner, width, height), ('outside', outer, width+2*offset, height+2*offset)]:
            bound = wire.BoundingBox()
            dimensions = [bound.xlen, bound.ylen]
            expected_area = width_mm*height_mm if name=='inlet' else math.pi*(width_mm/2)**2
            area = cq.Face.makeFromWires(wire).Area()
            if (max(abs(x-y) for x,y in zip(dimensions, (width_mm,height_mm))) > .01
                    or abs(area-expected_area) > .01*max(width_mm,height_mm)):
                raise ValueError('Saved STEP collar profile differs from the issued section')
            measurements[name+'_'+kind+'_mm'] = dimensions
    bound = solid.BoundingBox()
    if max(abs(bound.zmin+entry), abs(bound.zmax-taper-exit_length)) > .01:
        raise ValueError('Saved STEP extent differs from the issued collar and taper lengths')
    stations = [v.Center().z for v in solid.Vertices()]
    start, end = (min(stations,key=lambda z:abs(z-target)) for target in (0,taper))
    if abs(start)>.01 or abs(end-taper)>.01 or start>=end:
        raise ValueError('Saved STEP collar junctions differ from the issued taper stations')
    return dict(**measurements, overall_length_mm=bound.zlen, inlet_collar_mm=start-bound.zmin,
                taper_mm=end-start,outlet_collar_mm=bound.zmax-end,volume_m3=solid.Volume()/1e9,
                step_sha256=file_hash(path), tolerance_mm=.01)


def worker(source, folder, action):
    from importlib.metadata import version
    if (version('cadquery'),version('cadquery-ocp')) != ('2.6.1','7.8.1.1.post1'):
        raise ValueError('Use the pinned CadQuery 2.6.1 / OCP 7.8.1.1.post1 runtime')
    if action=='run':
        cadquery_rect_round.run(source, folder)
    spec = cadquery_rect_round.validate(json.loads(source.read_text(encoding='utf-8-sig')))
    kernel = json.loads((folder/'kernel-review.json').read_text())
    if kernel['source_sha256'] != file_hash(source) or [r['id'] for r in kernel['results']] != [r['id'] for r in spec['cases']]:
        raise ValueError('The kernel issue differs from the selected fitting source')
    result = {}
    for row, cached in zip(spec['cases'],kernel['results'],strict=True):
        name = row['id']
        expected = {name+'.step', name+'.brep', name+'-inner.brep', name+'-outer.brep'}
        if set(cached['artifacts']) != expected or any(file_hash(folder/n)!=cached['artifacts'][n] for n in expected):
            raise ValueError('Fitting STEP or BRep artifacts changed')
        result[name] = measure_step(folder/(name+'.step'), row)
    return result


def drawing(name, dims, basis):
    w,h = dims['inlet_bore_mm']; ow,oh = dims['inlet_outside_mm']
    d, _ = dims['outlet_bore_mm']; od, _ = dims['outlet_outside_mm']
    factor = next((s for s in (1,2,4,5,10,20,25,50,100,200) if ow+od <= 198*s and max(oh,od)<=82*s and dims['overall_length_mm']<=178*s), None)
    if factor is None:
        raise ValueError('Fitting sections exceed supported A4 detail scale')
    x_left, x_right, y = 24*factor+ow/2, 276*factor-od/2, 113*factor
    entities = []
    def add(key, kind, layer, **fields):
        entities.append(dict(id=key,kind=kind,layer=layer,source=basis,classification='given',**fields))
    for key,width,height in [('bore',w,h),('outside',ow,oh)]:
        add('in-'+key,'polyline','PROFILE',closed=True,points=[[x_left+a*width/2,y+b*height/2] for a,b in [(-1,-1),(1,-1),(1,1),(-1,1)]])
    for key,diameter in [('bore',d),('outside',od)]:
        add('out-'+key,'circle','PROFILE',center=[x_right,y],radius=diameter/2)
    add('clear-width','dimension','NOTES',p1=[x_left-w/2,y+h/2],p2=[x_left+w/2,y+h/2],distance=7*factor,text_height=2.4*factor)
    add('outside-height','dimension','NOTES',p1=[x_left-ow/2,y-oh/2],p2=[x_left-ow/2,y+oh/2],distance=7*factor,text_height=2.4*factor)
    # Dimension the three axial lengths along one baseline using the saved STEP junctions.
    station=83*factor
    for key in ('inlet_collar_mm','taper_mm','outlet_collar_mm'):
        stop=station+dims[key]
        add('axial-'+key,'dimension','NOTES',p1=[station,27*factor],p2=[stop,27*factor],distance=5*factor,text_height=2.4*factor)
        station=stop
    for i,(x,yy,txt) in enumerate([(14,61,'RECTANGULAR INLET'),(155,61,'CIRCULAR OUTLET'),
              (14,53,f'Bore {w:.2f} x {h:.2f}'),(155,53,f'Bore DIA {d:.2f}'),
              (14,46,f'Outside {ow:.2f} x {oh:.2f}'),(155,46,f'Outside DIA {od:.2f}'),
              (14,31,'INLET / TAPER / OUTLET'),
              (14,173,f'{name}   /   Overall length {dims["overall_length_mm"]:.2f} mm')]):
        add('note-'+str(i),'text','NOTES',insert=[x*factor,yy*factor],height=2.8*factor,rotation=0,text=txt)
    return dict(schema='bsa.drawing-document/1',source=basis,units='mm',blocks={},entities=entities,
                layers={'PROFILE':dict(color=7,lineweight=25),'NOTES':dict(color=7,lineweight=18)},
                sheet=dict(paper='A4',window=[0,0,291*factor,195*factor],scale=factor,title='DUCT TRANSITION   /   COLLAR SECTIONS',number=name,reference_length=40*factor))


def process(source, out, cadquery_python, *, action='run', autocad=None):
    from . import drawing_document
    source, out = Path(source).resolve(), Path(out).resolve()
    if not workspace.allowed(source) or not workspace.intake_output(out) or out==source or out in source.parents or action not in ('run','verify'):
        raise ValueError('Use a project fitting source and a separate output within the selected workspace')
    if cadquery_python is None:
        cadquery_python = workspace.ROOT / '.bsa/cadquery/Scripts/python.exe'
    if not Path(cadquery_python).is_file():
        raise ValueError('Run the Windows HVAC Setup profile or supply a pinned CadQuery interpreter')
    spec = cadquery_rect_round.validate(json.loads(source.read_text(encoding='utf-8-sig')))
    operands = [row['id'].casefold()+suffix for row in spec['cases'] for suffix in ('','-inner','-outer')]
    if len(operands)!=len(set(operands)):
        raise ValueError('Fitting IDs must keep all BRep filenames distinct')
    pin = file_hash(source)
    fresh = action=='run'
    if fresh and out.exists():
        raise ValueError('Fitting issue output already exists')
    stage = out.parent/('.bsa-fitting-'+uuid.uuid4().hex) if fresh else out
    if fresh:
        stage.mkdir(parents=True)
    try:
        bootstrap = ('import json,sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);'
                     'from bsa.fitting_detail import worker;print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])))')
        result = subprocess.run([str(Path(cadquery_python).resolve()),'-I','-c',bootstrap,str(Path(__file__).resolve().parents[2]),
                                 str(source),str(stage/'geometry'),action],capture_output=True,text=True,timeout=300)
        if result.returncode:
            raise ValueError('CadQuery readback failed. '+result.stderr[-1400:])
        sections = json.loads(result.stdout)
        sheets = {}
        for row in spec['cases']:
            name = row['id']; definition = drawing(name,sections[name],spec['source'])
            plan, folder = stage/('drawing-'+name+'.json'), stage/('sheet-'+name)
            if fresh:
                plan.write_text(json.dumps(definition,indent=2),encoding='utf-8')
                drawing_document.run(plan,folder,autocad=autocad)
            if json.loads(plan.read_text(encoding='utf-8'))!=definition:
                raise ValueError('Editable fitting drawing differs from reopened STEP sections')
            drawing_document.verify(plan,folder)
            saved=json.loads((folder/'drawing-result.json').read_text()); sheets[name]={k:saved[k] for k in ('dxf_sha256','native_reopen_pass')}
        receipt=dict(source_sha256=pin,cadquery='2.6.1',sections=sections,sheets=sheets,design_accepted=False)
        if file_hash(source)!=pin:
            raise ValueError('Fitting source changed during processing')
        if fresh:
            (stage/'issue.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');stage.rename(out)
        elif json.loads((out/'issue.json').read_text())!=receipt:
            raise ValueError('Fitting issue receipt differs from replay')
        return receipt
    finally:
        if fresh and stage.exists():
            shutil.rmtree(stage)
