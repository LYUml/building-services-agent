"""Place one reviewed air terminal and connect a straight duct through the trusted native bridge."""
import asyncio
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path

from . import workspace
from .revit_hvac_placement import inspect, load, number, positive_id, rehearse
from .source_refs import file_hash


def location(point):
    if not isinstance(point,list) or len(point)!=3:
        raise ValueError('Three internal-origin millimetre coordinates required')
    return [number(x) for x in point]


def pair_check(terminal, duct, point, far, tolerance):
    if math.dist(location(terminal['placement']['point']),point)>tolerance:
        raise ValueError('Placed terminal differs from the reviewed point')
    tc=terminal['mep']['connectors']; dc=duct['mep']['connectors']
    if len(tc)!=1 or len(dc)!=2 or any(c['domain']!='hvac' for c in [*tc,*dc]):
        raise ValueError('Expected one terminal connector and two HVAC duct connectors')
    t=tc[0]; near,free=sorted(dc,key=lambda c:math.dist(location(c['origin']),location(t['origin'])))
    if (math.dist(location(near['origin']),location(t['origin']))>tolerance or math.dist(location(free['origin']),far)>tolerance
            or set(t.get('connected_to',[]))!={duct['element_id']} or set(near.get('connected_to',[]))!={terminal['element_id']}
            or not t['is_connected'] or not near['is_connected'] or free['is_connected'] or free.get('connected_to')):
        raise ValueError('Expected reciprocal native connector references, coincident joint and one declared free end')
    if t['shape']!=near['shape'] or any(abs(number(t[k])-number(near[k]))>tolerance for k in (('diameter',) if t['shape']=='round' else ('width','height'))):
        raise ValueError('Connected terminal and duct sections differ')
    return dict(native_connection_pass=True,terminal_id=terminal['element_id'],duct_id=duct['element_id'],
                terminal_uid=terminal['unique_id'],duct_uid=duct['unique_id'],joint_mm=t['origin'],free_end_mm=free['origin'],
                shape=t['shape'],size_mm={k:t[k] for k in ('width','height','diameter') if k in t})


async def call(session, tool, args):
    reply=await session.call_tool(tool,args)
    text='\n'.join(part.text for part in reply.content if hasattr(part,'text'))
    if reply.isError or text.startswith('Error:'):
        raise ValueError(tool+' refused the requested operation. '+text[:700])
    return json.loads(text)


async def active(session,model):
    health=await call(session,'horizun_health',{})
    document=health.get('active_document') or {}
    if (health.get('horizun_commit')!='f0384484ea994c93e16dddf9e023dc18b76cbc67' or not document.get('path')
            or Path(document['path']).resolve()!=model or document.get('is_workshared') is not False or document.get('is_family_document') is not False):
        raise ValueError('The pinned bridge must identify the selected standalone Revit project as active')


async def read_elements(session,model,ids):
    await active(session,model)
    d=await call(session,'horizun_query_model',dict(element_ids=ids,include_links=False,coordinate_units='mm',include_mep=True,include_orientation=True))
    if (d.get('include_links') is not False or d.get('coverage_complete') is not True
            or d.get('truncated') or d.get('unreadable_total') or any(r.get('source_kind')!='host' for r in d['rows'])
            or {r['element_id'] for r in d['rows']}!=set(ids)):
        raise ValueError('Incomplete native element readback')
    return {r['element_id']:r for r in d['rows']}


async def create(session,model,element,key):
    args=dict(target_document=str(model),units='mm',elements=[element],validation_mode='revit_rollback')
    await active(session,model)
    pre=await call(session,'horizun_create_elements',dict(args,dry_run=True))
    rehearsal=pre.get('api_rehearsal') or {}
    provisional=rehearsal.get('provisional_verification',[])
    if (pre.get('valid')!=1 or pre.get('invalid') or rehearsal.get('transaction_status')!='RolledBack'
            or rehearsal.get('changes_applied') is not False or rehearsal.get('provisional_elements_absent') is not True
            or len(provisional)!=1 or provisional[0].get('verified') is not True or not pre.get('confirmation_token')):
        raise ValueError('Native rollback rehearsal failed. '+str(pre.get('errors')))
    await active(session,model)
    saved=await call(session,'horizun_create_elements',dict(args,dry_run=False,confirmation_token=pre['confirmation_token'],idempotency_key=key))
    if (saved.get('transaction_status')!='Committed' or saved.get('created_verified')!=1
            or len(saved.get('rows',[]))!=1 or saved['rows'][0].get('verified') is not True):
        raise ValueError('Native creation did not verify the issued element')
    return {k:saved['rows'][0][k] for k in ('element_id','unique_id')}


def store(path,value):
    temp=path.with_suffix('.tmp'); temp.write_text(json.dumps(value,indent=2),encoding='utf-8');os.replace(temp,path)


@contextmanager
def author_lock(folder):
    # OS locks release on process termination. Keep the inode stable between retries.
    with (folder/'issue.lock').open('a+b') as lock:
        if lock.tell()==0:
            lock.write(b'0');lock.flush()
        lock.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield


async def issue(session,model,placement,route,state,folder,verify):
    element=placement['horizun_rehearsal']['elements'][0]
    point=location(element['point']);tolerance=number(route['tolerance_mm'])
    if not verify and 'terminal' not in state:
        state['terminal']=await create(session,model,element,'bsa-terminal-'+state['key']);store(folder/'state.json',state)
    tid=state['terminal']['element_id']; terminal=(await read_elements(session,model,[tid]))[tid]
    if (terminal['unique_id']!=state['terminal']['unique_id'] or terminal.get('type_id')!=element['type_id']
            or math.dist(location(terminal['placement']['point']),point)>tolerance):
        raise ValueError('Native terminal identity, type or position differs from the issue')
    ports=terminal['mep']['connectors']
    if len(ports)!=1 or ports[0]['domain']!='hvac' or ports[0]['shape'] not in ('round','rectangular'):
        raise ValueError('A single round or rectangular HVAC terminal port is required')
    port=ports[0]; start=location(port['origin'])
    direction=route['direction']
    if direction=='from_placement_to_connector':
        delta=[a-b for a,b in zip(start,point)]; mag=math.hypot(*delta)
        if mag<=tolerance: raise ValueError('Connector coincides with insertion point. Supply an explicit unit direction')
        direction=[x/mag for x in delta]
    else:
        direction=location(direction)
        if abs(math.hypot(*direction)-1)>1e-6: raise ValueError('Duct direction must be a unit vector')
    far=[x+dx*route['length_mm'] for x,dx in zip(start,direction)]
    if not verify and 'duct' not in state:
        if port['is_connected']: raise ValueError('Selected terminal connector already has a peer')
        segment=dict(kind='duct',type_id=route['duct_type_id'],system_type_id=route['system_type_id'],level_id=element['level_id'],
                     start=start,end=far,**{k:port[k] for k in (('diameter',) if port['shape']=='round' else ('width','height'))})
        state['duct']=await create(session,model,segment,'bsa-duct-'+state['key']);store(folder/'state.json',state)
    did=state['duct']['element_id']; rows=await read_elements(session,model,[tid,did]);duct=rows[did]
    if duct['unique_id']!=state['duct']['unique_id'] or duct['type_id']!=route['duct_type_id']:
        raise ValueError('Native duct identity or type differs from the issue')
    if not verify and not rows[tid]['mep']['connectors'][0]['is_connected']:
        near=min(duct['mep']['connectors'],key=lambda c:math.dist(location(c['origin']),start))
        args=dict(target_document=str(model),units='mm',tolerance=tolerance,on_row_failure='abort',
                  actions=[dict(key='terminal-joint',operation='connect',a_element_id=tid,a_connector=port['id'],b_element_id=did,b_connector=near['id'])])
        await active(session,model)
        preview=await call(session,'horizun_connect_mep',dict(args,dry_run=True))
        if not preview.get('confirmation_token'):raise ValueError('Native connector preview refused the joint. '+str(preview.get('rows',''))[:900])
        await active(session,model)
        await call(session,'horizun_connect_mep',dict(args,dry_run=False,confirmation_token=preview['confirmation_token'],idempotency_key='bsa-joint-'+state['key']))
        rows=await read_elements(session,model,[tid,did])
    result=pair_check(rows[tid],rows[did],point,far,tolerance)
    return dict(**result,approved_route_length_mm=route['length_mm'],model_sha256_on_disk=file_hash(model),
                live_host_readback=True,design_accepted=False)


def run(review,route_path,model_path,out,bridge,*,verify=False,saved_model=None):
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    review,route_path,folder=map(lambda p:Path(p).resolve(),(review,route_path,out))
    if not workspace.allowed(review) or not workspace.allowed(route_path) or not workspace.intake_output(folder):
        raise ValueError('Use project inputs and a project issue directory')
    placement,route=load(review),load(route_path)
    h=placement.get('horizun_rehearsal') or {}; elements=h.get('elements',[])
    if (placement.get('status')!='pass' or len(elements)!=1 or len(placement['placements'])!=1
            or placement['placements'][0]['role'] not in ('SupplyDiffuser','ReturnDiffuser') or not h.get('dry_run')):
        raise ValueError('A passing native-mapped placement review for one air terminal is required')
    model=Path(model_path).resolve()
    if (model!=Path(h['target_document']).resolve() or not workspace.intake_output(model) or model.suffix.lower()!='.rvt'
            or not bridge or not Path(bridge).is_file()):
        raise ValueError('Select a project RVT working copy and the installed signed Horizun executable')
    if (set(route)!={'basis','duct_type_id','system_type_id','length_mm','direction','tolerance_mm'} or not isinstance(route['basis'],str) or not route['basis'].strip()
            or number(route['length_mm'])<=0 or number(route['tolerance_mm'])<=0):
        raise ValueError('Supply an explicit duct basis, type, system, length, direction and tolerance')
    positive_id(route['duct_type_id']);positive_id(route['system_type_id'])
    if route['direction']!='from_placement_to_connector' and abs(math.hypot(*location(route['direction']))-1)>1e-6:
        raise ValueError('Supply an explicit unit vector or the declared radial direction')
    pin=placement['inputs'][str(model)]
    for raw,expected in placement['inputs'].items():
        target=Path(raw).resolve()
        if not workspace.allowed(target) or (target!=model and file_hash(target)!=expected):raise ValueError('Placement input changed')
    roles=placement.get('source_roles',{})
    if set(roles)!={'floor','placement','model','mapping'} or set(roles.values())!=set(placement['inputs']) or Path(roles['model']).resolve()!=model:
        raise ValueError('Create a source-bound placement review for this RVT before native authoring')
    tolerance_m=number(placement['tolerance_m'])
    replay=inspect(load(Path(roles['floor'])),load(Path(roles['placement'])),tolerance_m)
    if replay['status']!='pass' or replay['placements']!=placement['placements']:
        raise ValueError('Placement review differs from the original plan or floor boundaries')
    expected=dict(rehearse(replay,load(Path(roles['mapping'])),pin,tolerance_m),target_document=str(model))
    if h!=expected:raise ValueError('Native request differs from the authorised position and family mapping')
    active_model=model if saved_model is None else Path(saved_model).resolve()
    if saved_model is not None and (not verify or not workspace.allowed(active_model) or active_model.suffix.lower()!='.rvt' or not active_model.is_file()):
        raise ValueError('Select a saved project RVT revision only for native verification')
    key=hashlib.sha256((str(model)+file_hash(review)+file_hash(route_path)).encode()).hexdigest()
    path=folder/'state.json'
    def read_state():
        state=load(path)
        if state['key']!=key: raise ValueError('Existing native issue uses different inputs')
        return state
    async def execute(state):
        params=StdioServerParameters(command=str(Path(bridge).resolve()),env=dict(os.environ))
        async with stdio_client(params) as streams,ClientSession(*streams) as s:
            await s.initialize()
            return await issue(s,active_model,placement,route,state,folder,verify)
    if verify:
        state=read_state()
        if not {'terminal','duct'}<=set(state): raise ValueError('Creation of the terminal and duct is incomplete')
        return asyncio.run(execute(state))
    if not folder.exists():folder.mkdir(parents=True,exist_ok=True)
    with author_lock(folder):
        if path.exists():
            state=read_state()
        else:
            if any(v.name!='issue.lock' for v in folder.iterdir()) or file_hash(model)!=pin:
                raise ValueError('A new native issue requires an empty directory and the exact reviewed RVT copy')
            state=dict(key=key,source_model_sha256=pin);store(path,state)
        result=asyncio.run(execute(state))
        store(folder/'connected.json',result)
        return result
