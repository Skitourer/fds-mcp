# ADR 0022 – Tenability criteria and ASET

- Status: accepted (2026-12)
- Context: a fire safety study ends with an ASET, the time before conditions become
  untenable on the escape routes. Reading device curves one by one with a threshold
  (ADR 0010) does not combine gases into a toxic dose, and the users' electric vehicle
  studies need irritant gases such as HF. The result must be defensible: a reviewer has
  to see every value and assumption.
- Decision: a pure module `tenability.py` and the tool `fds_check_tenability`. The
  input file tells what each `&DEVC` measures; visibility, gas temperature and radiant
  flux are compared with their limits, the asphyxiant FED (CO, HCN, CO2) is integrated
  and the irritant FEC (HF, HCl, HBr, SO2, NO2, acrolein, formaldehyde) computed with
  the ISO 13571:2012 formulas, gas devices being combined by point. Every default
  (five limits, every Fi) is a parameter; the result returns the values used, their
  sources and the list of assumptions. `fds_write_report` gets a "Tenability (ASET)"
  section with the same values and assumptions.
- Consequences: one call gives the ASET with its explanation; missing devices come with
  the record to add. Heat doses, oxygen depletion and occupant movement are not
  modelled; the engineer chooses where devices are and which limits apply.
- Rejected: limits fixed in the code (users follow different regulations); computing
  from slices (heavier, and devices are what studies already place on escape routes);
  the FDS `FED` quantity only (it gives no FEC and hides its formula, but it is read
  when present).
