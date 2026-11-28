## Review CFD evidence

Resolve case inputs against their purpose and source. Use the experiment's
geometry, openings, fire and sensor locations for experimental comparison.
Record conflicts with teaching examples and bind each accepted interpretation
to the case. Keep experimental cases and design scenarios identifiable in the
run matrix, with sensitivity runs linked to their paired baseline. Leave
ambiguous case counts unresolved.

Track native solver completion, comparison with experimental measurements,
mesh and model sensitivity, and design criteria as separate checks. The FDS
probe in `docs/REUSE_SURVEY.md` checks saved output for its pinned case. For an
experimental comparison, reconcile saved device IDs, coordinates, units and
sampling windows with the source measurement locations and time basis before
calculating errors. Identify digitized quantities and their precision. A fit
to the same measurements is dependent evidence. For mesh, SGS or model constant
comparisons, record the intended change, hold the other relevant inputs fixed
and compare the same observations and averaging windows across runs.

For a saved OpenFOAM fixed-step steady segment, use
`bsa openfoam-history-review` or MCP `bsa_review_openfoam_history` with the
explicit project, matching patch histories, and declared source and observer
basis. Read flow, mass balance and pressure stability separately. For saved
physical-time pressure histories, use `bsa openfoam-pressure-review` or MCP
`bsa_review_openfoam_pressure`. Bind the pressure definitions and keep the
selected restart segment and exact time window from `docs/simulation/OPENFOAM_TRANSIENT.md`.
Treat steady
window stability, grid/domain sensitivity and experimental agreement as distinct
evidence when assessing a pressure claim.

For smoke-layer acceptance, record the adopted interface definition, evaluation
locations and time window, and treatment of weak stratification or temporary
excursions. Keep cases with missing criteria pending. Tie figures and metrics
to the saved input deck, solver version and native result files.
