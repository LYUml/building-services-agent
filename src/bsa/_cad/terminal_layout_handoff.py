"""Recover approved drawing conventions and rematch a current native source."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import cad_intake, duct_schedule, duct_sheet, terminal_layout_binding, workspace
from .source_refs import file_hash, reference, resolve_reference


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path, data):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, indent=2, allow_nan=False)


def approved_profile(review, root):
    roles = ('delivery', 'preparation', 'interpretation')
    if (not isinstance(review, dict) or set(review) != {*roles, 'plot_visual_review', 'reviewed_pdf_sha256', 'reviewer'}
            or review['plot_visual_review'] != 'pass' or not isinstance(review['reviewer'], str)
            or not review['reviewer'].strip()):
        raise ValueError('Explicit review of the prior terminal delivery plot required')
    paths = []
    for role in roles:
        ref = review[role]
        if not isinstance(ref, dict) or ref.get('workspace') != 'project':
            raise ValueError('Handoff evidence must be in the same selected project')
        paths.append(resolve_reference(ref))
    delivery, prep, interpretation = paths
    previous, prepared, spec = [read(path) for path in paths]
    if (delivery.name != 'terminal-delivery.json' or prep.name != 'binding-review.json'
            or previous['native_reopen_pass'] is not True or prepared['status'] != 'ready'
            or prepared['inputs'].get(str(interpretation)) != review['interpretation']['sha256']
            or previous.get('airflow_review', {}).get('status') not in ('pass', 'not_requested')):
        raise ValueError('Prior preparation and successful terminal delivery do not establish this interpretation')
    for name, filename in (('binding', 'binding.json'), ('settings', 'revision-settings.json')):
        path = (prep.parent / filename).resolve()
        if (prepared.get(name) != filename or not path.is_relative_to(root)
                or previous['inputs'].get(str(path)) != file_hash(path)):
            raise ValueError('Prior delivery did not use the reviewed preparation bindings')

    for name, filename in (('dwg', 'native/Supply Air Distribution.dwg'),
                           ('pdf', 'native/Supply Air Distribution.pdf'),
                           ('reopened_dxf', 'native/reopened/source-export.dxf'),
                           ('native_receipt', 'native/native-sheet.json'),
                           ('terminal_connections', 'terminal-connections.json')):
        artifact = previous['artifacts'][name]
        path = (delivery.parent / filename).resolve()
        if (artifact['path'] != filename or not path.is_relative_to(root) or file_hash(path) != artifact['sha256']
                or (name == 'pdf' and artifact['sha256'] != review['reviewed_pdf_sha256'])):
            raise ValueError('Prior native output or reviewed plot differs from the accepted artifacts')
    # Only drafting conventions cross a revision. The current inputs supply all
    # engineering data, including node coordinates and any revised allocation.
    profile = {key: spec[key] for key in ('layers', 'label_layer', 'label_tolerance_m', 'schedule')}
    if not isinstance(profile['schedule'], dict):
        raise ValueError('Prior accepted preparation must contain a verified schedule grid')
    return profile


def record_approval(delivery, preparation, interpretation, reviewer, output):
    """Bind an explicit human plot review to the existing delivery and preparation."""
    delivery, preparation, interpretation, output = [Path(path).resolve() for path in
                                                      (delivery, preparation, interpretation, output)]
    root = workspace.project_root()
    sources = (delivery, preparation, interpretation)
    if (root is None or not all(path.is_relative_to(root) and workspace.allowed(path) for path in (*sources, output))
            or not workspace.intake_output(output) or output.exists()):
        raise ValueError('Use existing same-project evidence and a new approval file')
    refs = {role: reference(path) for role, path in zip(('delivery', 'preparation', 'interpretation'), sources, strict=True)}
    review = dict(refs, plot_visual_review='pass', reviewer=reviewer,
                  reviewed_pdf_sha256=read(delivery)['artifacts']['pdf']['sha256'])
    approved_profile(review, root)
    output.parent.mkdir(parents=True, exist_ok=True)
    write(output, review)
    return review


def resume(drawing, old_allocation, duct_project, current_basis, approval, output, autocad):
    sources = [Path(path).resolve() for path in (drawing, old_allocation, duct_project, current_basis, approval)]
    drawing, old_allocation, duct_project, current_basis, approval = sources
    output, autocad = Path(output).resolve(), Path(autocad).resolve()
    root = workspace.project_root()
    if (root is None or not all(path.is_relative_to(root) for path in [*sources, output])
            or not all(workspace.allowed(path) for path in sources) or not workspace.intake_output(output)):
        raise ValueError('Explicit same-project host workspace required for terminal handoff')
    if (drawing.suffix.lower() != '.dwg' or not autocad.is_file() or output.exists()
            or any(output == path or output in path.parents for path in [*sources, autocad])):
        raise ValueError('Current DWG, AutoCAD Core Console and a fresh output required for handoff')
    pins = {str(path): file_hash(path) for path in sources}
    fresh = read(current_basis)
    if not isinstance(fresh, dict) or set(fresh) != {'basis', 'nodes_m'}:
        raise ValueError('Supply the current basis and independent node coordinates only')
    profile = approved_profile(read(approval), root)
    output.mkdir(parents=True)
    interpretation = output / 'interpretation.json'
    write(interpretation, {**profile, **fresh})
    exported = cad_intake.export_dwg(drawing, output / 'readback', autocad)
    with TemporaryDirectory(prefix='.current-schedule-', dir=output) as temporary:
        schedule = duct_schedule.run(duct_project, Path(temporary) / 'check', allocation_path=old_allocation,
                                     allocation_sha256=pins[str(old_allocation)])
        if schedule['status'] != 'pass':
            raise ValueError('Current independently calculated duct schedule must pass before handoff')
        current_cells = {row['id']: duct_sheet.cell_values(row) for row in schedule['sections']}
        prepared = terminal_layout_binding.prepare(exported, old_allocation, duct_project, interpretation,
                                                   output / 'bindings', current_schedule=current_cells)
    if (any(file_hash(path) != sha for path, sha in pins.items()) or approved_profile(read(approval), root) != profile):
        raise ValueError('Current inputs or accepted evidence changed during handoff')
    receipt = dict(status=prepared['status'], approval=reference(approval), inputs=pins,
                   current_dxf=reference(exported), interpretation=reference(interpretation),
                   binding_review=reference(output / 'bindings' / 'binding-review.json'),
                   reused=list(profile), prefilled_handle_count=prepared['prefilled_handle_count'],
                   required_handle_count=prepared['required_handle_count'])
    write(output / 'handoff.json', receipt)
    return receipt
