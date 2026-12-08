"""Surveyed drawing repositories, engineering entry points and source maintenance boundaries."""


def catalogue():
    rows=[]

    def add(repo, status, entry, use, evidence, *, source_boundary, source_evidence=None):
        rows.append(dict(repository=repo, status=status, entry=entry, use=use, evidence=evidence,
                         source_boundary=source_boundary, source_evidence=source_evidence or evidence))

    coord="docs/workflow/COORDINATION_TOOLS.md"
    survey="docs/REUSE_SURVEY.md"
    early="docs/research/reuse-candidates-2026-11-09.json"
    freecad="docs/cad/OSE_FREECAD_TRIAL.md"
    fittings="docs/air/FITTING_UPSTREAM_SCREEN.md"
    add("KLEGB/MOOSAS","callable","bsa coordination rooms / floor-plan","Boundary recognition, area and height in the source frame","docs/evidence/native-sales-floor.json",
        source_boundary="external_source", source_evidence="scripts/probe_moosas_transform.py")
    add("DynamoDS/DynamoRevit","hosted","bsa coordination floor-graph","Revit's installed manual Dynamo host runs the reviewed native room, family, duct and connector operations","docs/evidence/native-sales-floor.json",
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/revit_floor_node.py")
    add("HorizunGroup/horizun-revit-mcp","callable","bsa coordination revit-terminal","Signed bridge for native family, straight duct and physical peer checks",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/revit_terminal_link.py")
    add("SurajCCtech/HVAC-AI-Autoconnec","interchange","bsa revit-prepare-hvac-placement / bsa coordination floor-plan --placement-input","Model-bound VAV and diffuser point interchange, native connections and saved 70 mm relocation. The producer licence is unverified","docs/evidence/floor-placement-and-product.json",
        source_boundary="bsa_implementation", source_evidence="src/bsa/_bim/revit_hvac_placement.py")
    add("Thaynabarreiro/revit-hydro-designer","callable","bsa hydro-cold-water","Residential cold-water quantities and diameters from reviewed fixtures","src/bsa/_water/hydro_vendor/upstream.json",
        source_boundary="vendored_source")
    add("chuongmep/OpenMEP","reference",None,"Reviewed Revit fitting calls. The native host already supplies the required factories","adapters/openmep/research.json",
        source_boundary="research_or_trial")
    add("rui-branco/revit-mcp","reference",None,"ExternalEvent patterns. Its reviewed pipe geometry lacks native MEP connectors",survey,
        source_boundary="research_or_trial")
    add("lookup-foundation/RevitLookup","reference",None,"Interactive inspection reference. Current readback uses native connector and parameter queries",survey,
        source_boundary="research_or_trial")
    add("geberit/Revit.TestRunner","reference",None,"Native test harness evaluated against this Revit host. Keep host-version admission separate from a test passing",survey,
        source_boundary="research_or_trial")
    add("DrunkOnJava/rvt-rs","callable","bsa revit-file-metadata","Offline RVT identification and metadata before native reopening",survey,
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/revit_file_metadata.py")
    add("autodesk-platform-services/aps-revit-automation-cli","conditional",None,"Cloud engine, app bundle and work-item lifecycle require an authorised APS service",survey,
        source_boundary="research_or_trial")
    add("autodesk-platform-services/aps-da-cli","conditional",None,"Alternative APS work-item client. No cloud execution evidence on this floor",survey,
        source_boundary="research_or_trial")
    add("IfcOpenShell/IfcOpenShell","callable","bsa ifc-openings run / ids; bsa workflow; bsa ifc-port-bcf","IFC geometry, IfcTester IDS, isolated IfcMCP properties and bcf-client issues. Bonsai GUI remains a reference",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/ifc_openings.py")
    add("Show2Instruct/bonsai-mcp","reference",None,"Bonsai scene-authoring bridge. Editable IFC authoring already uses the verified IfcOpenShell path","THIRD_PARTY.md",
        source_boundary="research_or_trial")
    add("ThatOpen/engine_web-ifc","callable","bsa ifc-openings sections","Independent sections and actual saved wall-opening contours","adapters/web-ifc/package-lock.json",
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/wall-sections.cjs")
    add("elalish/manifold","callable","bsa ifc-openings verify","Independent solid and clearance checks on reopened IFC geometry",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/contact_clearance.py")
    add("buildingSMART/BCF-XML","schema","bsa ifc-port-bcf / ifc-port-bcf-verify","Standards-based issue viewpoints, selected components and archive verification",survey,
        source_boundary="data_or_standard", source_evidence="src/bsa/_bim/ifc_port_bcf.py")
    add("mozman/ezdxf","callable","bsa drawing run; bsa coordination floor-sheet","Editable native entity generation and independent reload for the floor plan and schedule",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/drawing_document.py")
    add("ckjellson/textalloc","callable","bsa drawing run","Allocated callouts on editable sheets via the drawing-labels recipe","docs/cad/DRAWING_DOCUMENT.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/drawing_labels.py")
    add("secnot/rectpack","callable","bsa drawing run","Fixed-scale view packing via the drawing-layout recipe","docs/cad/DRAWING_DOCUMENT.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/drawing_layout.py")
    add("gitlab.com/graphviz/graphviz","callable","bsa drawing run","Topology to editable system diagrams via the drawing-graph recipe",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/drawing_graph.py")
    add("DomCR/ACadSharp","callable","bsa dwg-readback","Independent DXF/DWG handle, geometry and dimension inventory",coord,
        source_boundary="external_runtime", source_evidence="adapters/acadsharp/Bsa.DwgReadback.csproj")
    add("U-C4N/Autocad-MCP","callable","bsa workflow","Upstream source and schedule reader on the guarded AutoCAD path","docs/cad/AUTOCAD_SCHEDULE_PROVIDER.md",
        source_boundary="external_source", source_evidence="scripts/write_uc4n_schedule.py")
    add("dcc-mcp/dcc-mcp-autocad","host_blocked",None,"Core import failed host admission in the same-DWG trial","docs/cad/AUTOCAD_SOURCE_PROVIDER.md",
        source_boundary="research_or_trial")
    add("thewisekape/autocad-mcp","reference",None,"Separate AutoCAD bridge. Guarded document-specific operations already have a verified entry",early,
        source_boundary="research_or_trial")
    add("LibreDWG/libredwg","limited",None,"Recorded reader trial found inconsistent JSON. ACadSharp supplies the independent inventory",survey,
        source_boundary="research_or_trial")
    add("qcad/qcad","reference",None,"Community CAD reference. The proposed Professional batch plot path needs its own licensed runtime",survey,
        source_boundary="research_or_trial")
    add("CadQuery/cadquery","callable","bsa coordination fitting","Parametric hollow fitting, reopened STEP sections and dimensioned collar drawings","adapters/cadquery/README.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/cadquery_rect_round.py")
    add("CadQuery/OCP","dependency","bsa coordination fitting","Pinned Python bindings used by the native fitting worker","adapters/cadquery/README.md",
        source_boundary="external_runtime", source_evidence="adapters/cadquery/requirements.lock")
    add("Open-Cascade-SAS/OCCT","dependency","bsa coordination fitting","Geometry kernel beneath the checked STEP worker","adapters/cadquery/README.md",
        source_boundary="external_runtime")
    add("FreeCAD/FreeCAD","host_blocked",None,"The recorded Windows trial could not load Part. CadQuery remains the tested solid-authoring route",freecad,
        source_boundary="research_or_trial")
    add("rkrenzler/ose-piping-workbench","limited",None,"Socket standards and fitting geometry reviewed. Native FreeCAD creation shares the Part dependency",freecad,
        source_boundary="research_or_trial")
    add("oddtopus/dodo","conditional",None,"FreeCAD piping workbench shares the native Part dependency",early,
        source_boundary="research_or_trial")
    add("neka-nat/freecad-mcp","conditional",None,"FreeCAD host bridge shares the native Part dependency",early,
        source_boundary="research_or_trial")
    add("specklesystems/speckle-server","reference",None,"Multi-application exchange and sharing. No deployed service or engineering round-trip evidence",early,
        source_boundary="research_or_trial")
    add("CalebBell/fluids","callable","bsa workflow","Source-bound duct and pipe losses, sizing and network iteration",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_networks/network.py")
    add("USEPA/WNTR","callable","bsa coordination module","Registered WNTR network provider for IFC-linked hydraulic calculations","docs/water/EPANET_PIPE_RULES.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_water/epanet.py")
    add("OpenWaterAnalytics/EPANET","dependency","bsa coordination module","Hydraulic solver behind WNTR, checked against an independent pipe equation","docs/water/EPANET_PIPE_RULES.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_water/epanet.py")
    add("e2nIEE/pandapower","callable","bsa workflow","Electrical load flow and source-bound editable single-line drawings","docs/power/THREE_PHASE_DRAWINGS.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_power/three_phase.py")
    add("LYUml/k-select-agent-toolkit","callable","bsa coordination terminal-product","Native diffuser selection report checked against the scheduled terminal and duty","docs/air/KSELECT_MCP_REUSE.md",
        source_boundary="same_owner_repo", source_evidence="src/bsa/_air/terminal_product.py")
    add("LYUml/dialux-agent-toolkit","callable","bsa coordination module (bsa.lighting-source-power)","Read native lighting reports into the existing source, room and power audit","docs/lighting/LIGHTING_SOURCE_AUDIT.md",
        source_boundary="same_owner_repo", source_evidence="src/bsa/lighting_audit/runtime.py")
    add("shapely/shapely","dependency","bsa coordination floor-plan","Polygon correspondence, ceiling coverage and engineering service areas","docs/evidence/native-sales-floor.json",
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/floor_branches.py")
    add("mikedh/trimesh","dependency","bsa workflow","Independent planar geometry and sectional audit tools for model-derived drawings","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/drawing_ifc_sections.py")
    add("ladybug-tools/honeybee-radiance","callable","bsa workflow","Source-linked lighting scene and analysis evidence","adapters/honeybee-scene/README.md",
        source_boundary="external_runtime", source_evidence="adapters/honeybee-scene/worker.py")
    add("LBNL-ETA/Radiance","dependency","bsa workflow","Installed optical solver used for illuminance and lighting-plan checks","adapters/honeybee-scene/README.md",
        source_boundary="external_runtime")
    add("NatLabRockies/OpenStudio","callable","bsa workflow","Energy model and thermal result handoff for engineering decisions","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_energy/energy.py")
    add("NatLabRockies/EnergyPlus","dependency","bsa workflow","Installed simulation engine and retained native result files","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_energy/energy.py")
    add("NatLabRockies/openstudio-mcp","reference",None,"A standalone MCP trial loaded the model and queried spaces and zones. The issued workflow uses the OpenStudio SDK and EnergyPlus","THIRD_PARTY.md",
        source_boundary="research_or_trial", source_evidence="scripts/probe_openstudio_mcp.py")
    add("LBNL-ETA/EnergyPlus-MCP","reference",None,"EnergyPlus tool interface screened alongside the local simulation pipeline","THIRD_PARTY.md",
        source_boundary="research_or_trial")
    add("TomLXXVI/python-hvac","data_only","python -m bsa.source_fitting_data","Pinned bounded coefficient tables for supported geometries and source cells",fittings,
        source_boundary="data_or_standard", source_evidence="src/bsa/_air/source_fitting_data.py")
    add("JeremySimonneau/hvac-fitting-loss","limited",None,"Scoped coefficient trial. Its bounds and geometry limit the fittings it can validate",fittings,
        source_boundary="research_or_trial", source_evidence="scripts/probe_hvac_pressure.py")
    add("TunaLobster/pyduct","reference",None,"Circular tapered branch correlation has a different geometric scope",fittings,
        source_boundary="research_or_trial")
    add("Jebraouilyass/Revit_Extensions","reference",None,"Inspected fitting reference without a verified reuse licence",fittings,
        source_boundary="research_or_trial")
    add("DaltonGOO/RevitMEPTransparent","reference",None,"Reviewed pressure server leaves the required fitting K calculation unimplemented",fittings,
        source_boundary="research_or_trial")
    add("pyswmm/swmm-python","host_blocked",None,"Native SWMM library failed host admission in the drainage trial","docs/water/SWMM_TRIAL.md",
        source_boundary="research_or_trial")
    add("USEPA/PPMtools","reference",None,"Stochastic water use requires a different fixture-demand basis","adapters/ppmtools/research.json",
        source_boundary="research_or_trial")
    add("firemodels/fds","callable","bsa workflow","Scoped fire-model output checks and retained verification case",survey,
        source_boundary="external_runtime", source_evidence="src/bsa/_simulation/fds_temperature.py")
    add("OpenFOAM/OpenFOAM-13","reference",None,"Reference route for fitting-loss studies. Project cases need suitable pressure measurement stations",fittings,
        source_boundary="research_or_trial")
    add("nomic-ai/aec-bench","benchmark",None,"Drawing review and cross-reference benchmark corpus","https://github.com/nomic-ai/aec-bench",
        source_boundary="data_or_standard")
    add("sylvainHellin/cobbie","reference",None,"BIM question answering. Current drawing acceptance requires native physical and dimensional readback","https://github.com/sylvainHellin/cobbie",
        source_boundary="research_or_trial")
    add("docling-project/docling","reference",None,"Document extraction for intake. The selected floor source is native RVT and its architectural link","https://github.com/docling-project/docling",
        source_boundary="research_or_trial")
    add("lbl-srg/modelica-buildings","reference",None,"Component dynamics for a separate controls or plant simulation assignment","https://github.com/lbl-srg/modelica-buildings",
        source_boundary="research_or_trial")
    add("buildingsmart-community/Community-Sample-Test-Files","dataset",None,"Public architectural and plumbing inputs for IFC verification",survey,
        source_boundary="data_or_standard")
    add("buildingSMART/Certification-datasets","dataset",None,"Pinned IFC interoperability samples used as source fixtures",survey,
        source_boundary="data_or_standard")
    add("magnetar-io/revit-test-datasets","dataset",None,"Pinned independent RVT regression data rather than a modelling engine",survey,
        source_boundary="data_or_standard")
    add("MineDojo/Voyager","reference",None,"Skill-library and feedback methodology reviewed for improvement trials",survey,
        source_boundary="research_or_trial")
    add("gepa-ai/gepa","reference",None,"Proposed instruction optimization for benchmark studies",survey,
        source_boundary="research_or_trial")
    add("ERGO-Code/HiGHS","dependency","python -m bsa.elbow_radius_selection","Choose feasible elbow radii within available straight lengths before IFC authoring","docs/air/ELBOW_RADIUS_SELECTION.md",
        source_boundary="external_runtime")
    add("scipy/scipy","dependency","python -m bsa.elbow_radius_selection","Pinned MILP interface for the elbow geometry selection constraints","docs/air/ELBOW_RADIUS_SELECTION.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_air/elbow_radius_selection.py")
    add("adamkucharski/pdf2plot","callable","bsa workflow","Native vector curves and source coordinates for manufacturer fan performance","docs/evidence/rectangular-air/tcf-vector-extraction.json",
        source_boundary="external_source", source_evidence="scripts/extract_tcf_vectors.py")
    add("pymupdf/PyMuPDF","dependency","bsa workflow","Pinned PDF drawing-path reader inside the isolated vector-curve worker","docs/evidence/rectangular-air/tcf-vector-extraction.json",
        source_boundary="external_runtime", source_evidence="scripts/extract_tcf_vectors.py")
    add("huangjn58/scientific-plot-digitizer","callable","python -m bsa.raster_chart_points","Convert selected raster chart pixels using checked calibration ticks before sizing","docs/workflow/RASTER_CHART_POINTS.md",
        source_boundary="vendored_source", source_evidence="third_party/scientific-plot-digitizer/upstream.json")
    add("live-clones/gmsh","dependency","Gmsh CLI on the exported BREP","Fuse and mesh the exported clear-air junction geometry. The retained mesh has checked port faces","docs/simulation/CFD_AIR_DOMAIN.md",
        source_boundary="external_producer", source_evidence="docs/simulation/CFD_NODE_ORDER.md")
    add("su2code/SU2","limited","python -m bsa.cfd_convergence","Reads saved solver histories. The tested junction has no adopted converged pressure for the sheet","docs/simulation/CFD_AIR_DOMAIN.md",
        source_boundary="external_producer", source_evidence="src/bsa/_simulation/cfd_convergence.py")
    add("OpenFOAM/OpenFOAM-12","callable","bsa openfoam-pressure-review / openfoam-history-review","BSA reads saved native solver output and checks pressure differences and mass flow","docs/evidence/openfoam-prescribed-flow.json",
        source_boundary="external_producer", source_evidence="src/bsa/_simulation/openfoam_history.py")
    add("decalage2/olefile","dependency","python -m bsa.rfa_metadata","Inspect native family file metadata when preparing a Revit family palette","docs/bim/RFA_METADATA.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/rfa_metadata.py")
    add("ladybug-tools/ladybug","callable","bsa workflow","Read EPW climate inputs and site solar context for source-linked studies","docs/energy/CLIMATE_CONTEXT.md",
        source_boundary="external_runtime", source_evidence="adapters/honeybee-scene/climate_worker.py")
    add("ladybug-tools/honeybee-energy","reference",None,"Honeybee model translation evaluated. Current tested energy workflow uses the source OpenStudio model",survey,
        source_boundary="research_or_trial")
    add("py-pdf/pypdf","dependency","bsa drawing run; bsa coordination floor-sheet","Verify physical page size, location and plotted calibration distance",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/cad_sheet.py")
    add("matplotlib/matplotlib","dependency","bsa workflow","Saved-model views and measured thermal result plots","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_energy/climate_context.py")
    add("RapidAI/RapidOCR","callable","python -m bsa.ocr","Source-page text and location extraction before drawing interpretation","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_workflow/ocr.py")
    add("PaddlePaddle/PaddleOCR","dependency","python -m bsa.ocr","Pinned local recognition and detection models used by the offline OCR adapter","THIRD_PARTY.md",
        source_boundary="external_runtime")
    add("microsoft/onnxruntime","dependency","python -m bsa.ocr","Native inference runtime for the source-page OCR models","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_workflow/ocr.py")
    add("opencv/opencv-python","dependency","python -m bsa.ocr","Image preprocessing inside the declared OCR runtime","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="pyproject.toml")
    add("modelcontextprotocol/python-sdk","dependency","bsa-mcp","Task discovery, tool transport and typed engineering invocation","docs/evidence/mcp-server.json",
        source_boundary="external_runtime", source_evidence="src/bsa/_platform/mcp_server.py")
    add("pytest-dev/pytest","dependency","bsa workflow","Required by the pinned IFC EXPRESS rule executor","THIRD_PARTY.md",
        source_boundary="external_runtime")
    add("benjaminp/six","dependency",None,"WNTR imports six on the tested Linux water profile",survey,
        source_boundary="external_runtime", source_evidence="pyproject.toml")
    add("yaml/pyyaml","reference",None,"Development skill validation only. It contributes no separate engineering drawing operation","THIRD_PARTY.md",
        source_boundary="dev_only", source_evidence="pyproject.toml")
    for item in rows:
        name=item["repository"]
        item["url"]="https://"+name if name.startswith("gitlab.com/") else "https://github.com/"+name
    return rows
