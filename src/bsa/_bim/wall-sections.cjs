// Read-only bridge to That Open's IFC parser, Boolean mesher and plane-section API.
const fs = require('node:fs');
const crypto = require('node:crypto');
const {createRequire} = require('node:module');
const {resolve} = require('node:path');
const IFC = createRequire(resolve(process.argv[4], 'package.json'))('web-ifc');

function ids(api, model, type, inherited = false) {
    const items = api.GetLineIDsWithType(model, type, inherited);
    return Array.from({length: items.size()}, (_, index) => items.get(index));
}

function readModel(api, path, planes) {
    const bytes = fs.readFileSync(path);
    const model = api.OpenModel(bytes, {COORDINATE_TO_ORIGIN: false, CIRCLE_SEGMENTS: 128});
    if (model < 0) throw Error('web-ifc could not open the model');
    try {
        if (api.GetModelSchema(model) !== 'IFC4') throw Error('Expected IFC4');
        const hosts = new Map(ids(api, model, IFC.IFCWALL, true).map(id =>
            [api.GetLine(model, id).GlobalId.value, id]));
        const voids = {};
        for (const id of ids(api, model, IFC.IFCRELVOIDSELEMENT)) {
            const rel = api.GetLine(model, id);
            const host = api.GetLine(model, rel.RelatingBuildingElement.value);
            const opening = api.GetLine(model, rel.RelatedOpeningElement.value);
            if (Object.hasOwn(voids, opening.GlobalId.value)) throw Error('Opening has more than one host');
            voids[opening.GlobalId.value] = host.GlobalId.value;
        }
        const sections = planes.map(({host, point, normal}) => {
            const cuts = api.GetSection(model, {point, normal}, {weld: 1e-6, closeGap: 0});
            const cut = cuts.find(item => item.expressID === hosts.get(host));
            if (!cut || !cut.closedLoops || cut.openChains || cut.earcutFailures) {
                throw Error('No closed independent wall section for host ' + host);
            }
            return {closed_loops: cut.closedLoops, lines: Array.from(cut.lines)};
        });
        return {sha256: crypto.createHash('sha256').update(bytes).digest('hex'), voids, sections};
    } finally {
        api.CloseModel(model);
    }
}

async function main() {
    const [source, revised] = process.argv.slice(2);
    if (!source || !revised) throw Error('Supply the issued and revised IFC paths');
    const planes = JSON.parse(fs.readFileSync(0, 'utf8'));
    const api = new IFC.IfcAPI();
    await api.Init();
    api.SetLogLevel(IFC.LogLevel.LOG_LEVEL_OFF);
    const version = api.GetVersion();
    if (version !== '0.0.81') throw Error('Expected web-ifc 0.0.81, found ' + version);
    const before = readModel(api, source, planes);
    const after = readModel(api, revised, planes);
    process.stdout.write(JSON.stringify({version, before, after}));
}

main().catch(error => { process.stderr.write(String(error) + '\n'); process.exitCode = 2; });
