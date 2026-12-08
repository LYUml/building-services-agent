"""Build an issued-pair IDS and execute the pinned upstream IfcTester audit."""
import json
from pathlib import Path

from . import ids_check, workspace
from .ifc_openings import PSET, issue_paths, load_issue
from .source_refs import file_hash


def run(source, requests, issue, out):
    from ifctester import facet, ids
    source, requests, issue = issue_paths(source, requests, issue)
    out = Path(out).resolve()
    if not workspace.intake_output(out) or out.exists() or out == issue or out in issue.parents:
        raise ValueError('Select a fresh project directory for the IDS audit')
    pins = file_hash(source), file_hash(requests)
    _, _, crossings, _ = load_issue(source, requests)
    contract = ids.Ids(title='Service opening coordination', description='Issued opening identities and clearance basis')
    for c in crossings:
        spec = ids.Specification(name=c.row['mark'], identifier=c.guid, ifcVersion=['IFC4'], minOccurs=1, maxOccurs=1)
        spec.applicability.extend([facet.Entity(name='IFCOPENINGELEMENT'), facet.Attribute(name='GlobalId', value=c.guid)])
        for key, value in [('Name', c.row['mark']), ('Tag', c.row['mark']), ('PredefinedType', 'OPENING')]:
            spec.requirements.append(facet.Attribute(name=key, value=value))
        for key, value in [('HostGlobalId', c.wall.element.GlobalId), ('ServiceGlobalId', c.service.GlobalId),
                           ('Basis', c.row['basis'])]:
            spec.requirements.append(facet.Property(propertySet=PSET, baseName=key, value=value))
        # IDS length constraints are SI, irrespective of the IFC's declared project units.
        spec.requirements.append(facet.Property(propertySet=PSET, baseName='ClearancePerSide',
                                                dataType='IFCLENGTHMEASURE', value=str(c.gap)))
        contract.specifications.append(spec)
    if pins != (file_hash(source), file_hash(requests)):
        raise ValueError('Opening request sources changed during IDS preparation')
    out.mkdir(parents=True)
    path = out/'openings.ids'
    if not contract.to_xml(str(path)):
        raise ValueError('Generated opening contract failed IDS XML schema validation')
    result = ids_check.run(path, issue/'revised.ifc', out/'audit')
    if pins != (file_hash(source), file_hash(requests)):
        raise ValueError('Opening request sources changed during IDS checking')
    report = dict(source_ifc_sha256=pins[0], requests_sha256=pins[1], requested_openings=len(crossings),
                  ids_sha256=file_hash(path), audited_ifc_sha256=result['inputs'][str((issue/'revised.ifc').resolve())],
                  **{k: v for k, v in result.items() if k != 'inputs'})
    (out/'issue.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    return report
