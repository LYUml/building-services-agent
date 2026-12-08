"""Compose an editable, dimensioned wall elevation using BSA's drawing and label adapters."""
from . import drawing_labels


def elevation(wall, crossings, number):
    wid = wall.element.GlobalId
    length, _, height = (float(v)*1000 for v in wall.size)
    legend = 36 + 6 * len(crossings)
    scale = next((s for s in (5, 10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 500)
                  if length <= 251*s and height <= (176-legend)*s), None)
    if scale is None:
        raise ValueError('Wall elevation and setting-out schedule do not fit an A4 sheet')
    extra_height = (176-legend)*scale-height
    x0, y0 = (length-283*scale)/2, -legend*scale-extra_height/2
    window = [x0, y0, x0+283*scale, y0+196*scale]
    source = f'Wall-local elevation and mid-wall material section, IFC host {wid}'
    entities, avoid, labels = [], [], []

    def add(entity_id, kind, layer, basis=source, **attrs):
        entities.append(dict(id=entity_id, kind=kind, layer=layer, source=basis,
                             classification='secondary_transcription', **attrs))

    def text(identity, value, x, y, size=2.5):
        add(identity, 'text', 'NOTES', text=value, insert=[x, y], height=size*scale, rotation=0)

    for i, ring in enumerate(wall.elevation_rings()):
        identity = f'{wid}-existing-{i}'
        add(identity, 'polyline', 'EXISTING', points=(ring*1000).round(8).tolist(), closed=True)
        avoid.append(identity)
    left = x0+10*scale
    table_top = y0+(legend-5)*scale
    columns = [left+offset*scale for offset in (0, 35, 81, 133, 198)]
    for i, heading in enumerate(['MARK', 'X FROM LEFT', 'Z ABOVE BASE', 'OPENING SIZE', 'CLEAR / SIDE']):
        text('heading-'+str(i), heading, columns[i], table_top, 2.4)
    text('host', f'HOST {wid}    /    EXISTING SHOWN THIN    /    COORDINATION ONLY',
         left, window[3]-17*scale, 2.3)
    for i, c in enumerate(crossings, 1):
        row = c.schedule()
        x, z, w, h = [row[k] for k in ('station_mm', 'centre_height_mm', 'width_mm', 'height_mm')]
        basis = f"Opening {c.guid} for service {c.service.GlobalId}, requested by {row['basis']}"
        if row['shape'] == 'circle':
            add(c.guid, 'circle', 'OPENINGS', basis, center=[x, z], radius=w/2)
            size = f'DIA {w:g}'
        else:
            add(c.guid, 'polyline', 'OPENINGS', basis, closed=True, points=[
                [x-w/2, z-h/2], [x+w/2, z-h/2], [x+w/2, z+h/2], [x-w/2, z+h/2]])
            size = f'{w:g} x {h:g}'
        avoid.append(c.guid)
        label = 'mark-'+c.guid
        text(label, row['mark'], x, z)
        labels.append(dict(id=label, target=c.guid))
        for j, value in enumerate([row['mark'], f'{x:g}', f'{z:g}', size, f'{c.gap*1000:g}']):
            text(f'row-{i}-{j}', value, columns[j], table_top-i*6*scale)
    layers = {name: dict(color=7, lineweight=weight)
              for name, weight in [('EXISTING', 18), ('OPENINGS', 35), ('NOTES', 18), ('LEADERS', 13)]}
    document = dict(schema='bsa.drawing-document/1', units='mm', source=source, layers=layers,
                    blocks={}, entities=entities, sheet=dict(paper='A4', window=window, scale=scale,
                    title='SERVICE OPENINGS  /  WALL ELEVATION', number=number.upper(), reference_length=40*scale))
    resolved, _ = drawing_labels.compose(dict(schema='bsa.drawing-labels/1', source=source, document=document,
        labels=labels, avoid=avoid, bounds=[window[0]+9*scale, table_top+3*scale, window[2]-9*scale, window[3]-19*scale],
        gap_mm=1, min_distance_mm=4, max_distance_mm=40, candidates=500, leader_layer='LEADERS'))
    return resolved
