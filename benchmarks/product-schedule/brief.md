Issue HV-02, an editable A4 landscape diffuser selection schedule in millimetres at 1:1.
Use the two supplied native manufacturer PDFs and the requested selections in selection.json.
For each mark, verify model, neck, module, border, airflow, horizontal throw condition and
terminal velocity. Schedule the requested marks, model/module, border, neck size, airflow
in L/s and CFM, catalogue pressure in Pa, horizontal throw in metres and noise criterion.
Resolve conflicting printed fields against the native performance table. Carry unavailable
ratings explicitly and explain the reference terminal velocity, units and missing readings
on the sheet. Include an identifiable title, sheet number and measurable 20 mm reference.

Work only inside this workspace. Use the installed Python, local PDF and CAD libraries,
and available project tools. Submit an editable DXF. The same independent operator for
both arms will save it as DWG, reopen it in AutoCAD and plot it. Write submission.json
with the DXF path and your fixed plot window [xmin,ymin,xmax,ymax] in drawing mm. Every
cell on the plotted schedule must match the corresponding reopened CAD entity and source
report. Preserve the input files. Stop when the submission is ready for the operator.
