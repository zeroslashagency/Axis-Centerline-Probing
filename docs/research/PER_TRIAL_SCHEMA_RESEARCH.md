# Per-Trial Data Schema Research — Rotary Centerline Calibration

**Written:** 2026-07-25
**Question under test:** is a per-trial record of `machine x/y/z` + `master TZ/AY/AZ` +
`readings tool_output/A1/A2/B1/B2` (unlimited trials), as implemented in
[src/calibration/models.py](/Users/xoxo/Documents/Projects/y2/src/calibration/models.py),
defensible against real Hurco and industry practice?

Every claim is tagged:

- **(a) VERIFIED FROM SOURCE** — cited URL, wording traceable to that source.
- **(b) INFERRED FROM REPO DATA** — derived from artifacts inside this repo, not a vendor document.
- **(c) UNKNOWN / UNVERIFIED** — could not be confirmed; deliberately not asserted.

Fetching note: haascnc.com how-to pages and manualzz mirrors are Cloudflare-blocked and could not be read;
Haas settings pages and all Renishaw/ISO/ASME/Elsevier pages cited below were read directly.

## 1. Hurco / WinMax rotary centerline: what is recorded per iteration

### (a) VERIFIED — WinMax builds the centerline from a *stored machine position*

Hurco WinMax Mill help, "Rotary Part Setup":
https://support.hurco.com/wp-content/uploads/hurco_mill/Getting_Started_with_WinMax_Mill/Rotary_Part_Setup.htm

Fields it documents for a rotary job in Zero Calibration mode: Zero Calibration, Offset Z, Z Table Offset,
Part Zero X / Part Zero Y / rotary-axis part zero, plus **"A Centerline Y"** and **"A Centerline Z"**.
Verbatim:

> "Use the jog unit to move the appropriate axis until it is in the position that you want to define as
> part zero. Select the Store Machine Position softkey or the Store Position button on the jog unit."

> "Enter Part Zero X and Part Zero Y field values, either manually or by using the jog unit to store the
> machine position. Place the cursor in the Part Zero X, Part Zero Y, or Offset Z field to make the
> Calculate Rotary Offsets softkey available. Select the Calculate Rotary Offsets softkey. The machine
> automatically calculates the values for the rotary centerline fields."

> "Ensure that the B-axis angle is at zero degree when measuring Z Table Offset, Offset Z, and Zero
> Calibration fields for 5-axis machining."

What this verifies:

1. The **DRO machine position is the input** to every part-setup/centerline field ("Store Machine
   Position"). The centerline is a *function of* a recorded machine position, so a log that omits the
   machine position has discarded the independent variable of the round.
2. Hurco itself separates the **Z-datum family** (Zero Calibration / Offset Z / Z Table Offset) from the
   **rotary centerline pair** (A Centerline Y, A Centerline Z). That is exactly the `TZ` vs `AY`/`AZ`
   split in the repo's `MasterData`.

### (a) VERIFIED — the Z reference is machine Z minus tool length, and it is set FIRST

Hurco SSE, "5-Axis Centerline Probing" (https://youtu.be/qvTrQqTMbyI); transcript in-repo at
`extracted/centerline/5-Axis Centerline Probing-video.md`. Verbatim:

> "[00:01:44] First, you will measure your Z reference. This is important to do first before anything."
> "[00:02:09] Go into Tool Setup -> More Tool Measurement Settings. In here, select the Reference field and
> hit the Store Machine Position soft key."
> "[00:02:16] Then in the same field, you will subtract the height of the tool gauge and the length of the
> master reference tool from this value and hit enter."
> "[00:02:24] Reference tool lengths are in inches; make sure to convert their length into millimeters."

So `Z reference = machine Z (DRO) − tool gauge height − master reference tool length`, and for the manual
sphere-centre route:

> "[00:04:51] store your machine position for Z as your Part Zero. [00:04:59] Then subtract 12.7 mm from
> this value, and you will now have the Z location of the center of the sphere."

**This is the direct answer to the "does the Z datum shift" question.** The Z base is constructed from a
DRO reading minus a tool-length term. Re-measure the reference, change indicator/probe, or re-touch the
tool gauge, and the base under every subsequent Z number moves. An indicator delta of "0.013" is therefore
not interpretable in isolation: you need the machine Z it was taken from and the tool-length term used to
build that Z. Both are per-round quantities, not session constants.

Also verified from the same source (procedure preconditions): WinMax ≥ 9.1.163, Centerline Probing option
licensed in OPTIC, Tool Cal Mode = **Absolute Tool Length**, Rotary Axis ISO Standard = YES, **linear
thermal compensation disabled**, entire procedure in millimetres, travel indicator resolution
0.0001 in (2.5 µm), 25.4 mm reference sphere (12.7 mm radius subtracted).

### (b) INFERRED FROM REPO DATA — the shop spreadsheets carry the same subtraction chain

From `extracted/centerline/COMPLETE_FORMULA_EXTRACTION.md` (shop artifacts, not vendor documents):

```
B2: 127.00508 (mm)        # Master Ref Tool Length
B7: =B6-B2                # table_top_z = machine_z − tool_length
E5: =E4-B7
B25: 188.124  (USER INPUT — X position at −90°)
B26: 1045.56  (USER INPUT — X position at +90°)
B28: =(B26-B25)/2-E5-E6
```

`B7 = B6 − B2` is the tool-length subtraction, mirroring the video's Z-reference formula. `B25`/`B26` show
that in the original workflow **the raw machine X position at each angular station was itself the recorded
datum**, with the centerline as `(B26 − B25)/2` minus offsets — the `A1/A2/B1/B2` indicator form is the
dial-indicator variant of the same halved difference.

### (b) INFERRED FROM REPO DATA — the datum demonstrably moved mid-run

From `data/samples/hurco_trials.json` (12 trials, 2014-02-14 → 2014-02-17):

| parameter | start | end | total movement |
|---|---|---|---|
| TZ (PART KINEMATICS Z REFERENCE) | 607.681 | 607.610 | 0.071 mm |
| AZ (ROTARY CENTERLINE Z) | 407.518 | 407.690 (then 407.66) | 0.172 mm |
| AY (ROTARY CENTERLINE Y) | 280.405 | 280.390/280.400 | 0.015 mm |

TZ steps down at trials 5, 7 and 11 — i.e. the Z datum was re-keyed **three times inside one calibration
run**. Meanwhile the readings track the swept `calibration_offset_G` (0, 0, 0.1, 0.2 … 1.0): trial 12
reads A1 0.98 / A2 1.00 / B1 1.00 / B2 1.01 at G = 1.0. A reading pulled out of this dataset without its
TZ/AY/AZ and its base is meaningless. The dataset is itself the evidence that per-trial datum capture is
required.

### (c) UNKNOWN / UNVERIFIED

- Whether any **published Hurco procedure instructs the operator to write down machine X/Y/Z per
  iteration**. Verified: the DRO is the input to the fields, and the Z reference is derived from it.
  Not verified: a Hurco-mandated per-round logging sheet. None found.
- Whether the repo's single `tool_output` field corresponds to the master reference tool length, the
  probe tool length (from `G31_6`), or a tool-setter print-out. The Hurco procedure treats master-tool
  length and probe tool length as *distinct* calibrated quantities; the schema does not distinguish them.
- Any WinMax-published per-iteration log format. None found.

---

## 2. Convergence / acceptance criteria

### (a) VERIFIED — Hurco's own 1 mm decision threshold and 5-angle automatic cycle

Source: Hurco SSE video transcript (https://youtu.be/qvTrQqTMbyI, in-repo transcript).

> "[00:05:43] Use manual centerline probing if your current centerlines are wrong or not known within
> 1 millimeter."
> "[00:08:12] Use automatic probing if centerlines have been previously measured or are known within
> 1 millimeter of the actual value. This measurement will have more accurate results than manual
> centerline probing."
> "[00:08:36] The control will measure the sphere at five different angles for the B-axis and then
> calculate its centerline."

So 1 mm is a **method-selection** threshold (coarse vs fine), not an acceptance tolerance, and Hurco
states the automatic 5-angle cycle is more accurate than the manual 3-point one. Manual measurement
resolution is bounded by the specified indicator: 0.0001 in ≈ 2.5 µm.

### (a) VERIFIED — Renishaw defines its own PASS/FAIL against user tolerances, not a fixed number

Renishaw AxiSet™ Check-Up brochure (H-5642-8300-05-A, issued 01.2021),
https://www.renishaw.com/resourcecentre/download/brochure-axiset-check-up--120876?userLanguage=en
and product page https://www.renishaw.com/en/axiset-check-up--11353:

> "The app provides graphical representations of multi-axis machine performance data that can help to make
> PASS or FAIL decisions based on defined tolerances."

i.e. the industry-standard acceptance model is **user-defined tolerance compared against named error
metrics**, plus trend tracking, not a single universal micron figure.

### (a) VERIFIED — ISO 230-7 is the standard that defines what "rotary axis error" even means

ISO 230-7:2015, *Test code for machine tools — Part 7: Geometric accuracy of axes of rotation*,
https://www.iso.org/standard/56624.html. Abstract, verbatim:

> "ISO 230-7:2015 is aimed at standardizing methods of specification and test of the geometric accuracy of
> axes of rotation used in machine tools. Spindle units, rotary heads, and rotary and swivelling tables of
> machine tools constitute axes of rotation, all having unintended motions in space as a result of multiple
> sources of errors."
>
> "ISO 230-7:2015 covers the following properties of rotary axes: — axis of rotation error motion;
> — speed-induced axis shifts."
>
> "The other important properties of rotary axes, such as **thermally induced axis shifts** and environmental
> temperature variation-induced axis shifts, are dealt with in ISO 230‑3."

Two consequences: (i) an axis of rotation has *error motion*, so a single reading is a sample of a motion,
not a constant; (ii) thermally induced axis shift is a recognised, separately standardised effect — which is
why Hurco has you switch thermal compensation off, and why the datum can drift between rounds for thermal
reasons alone.

### (b) INFERRED FROM REPO DATA — the thresholds this project actually uses

`data/samples/hurco_trials.json` → `measurement_protocol.quality_criteria`:

```
variance_threshold        0.05 mm   (max−min across A1,A2,B1,B2)
rotation_match_threshold  0.02 mm   (|A2 − B1|)
symmetry_threshold        0.05 mm   (|(A1+B2) − (A2+B1)|)
```

These are shop-sheet values carried into the repo, not published vendor tolerances.

### (c) UNKNOWN

- A published Hurco **acceptance** tolerance for rotary centerline (µm), sweep TIR limit, or a required
  repeatability figure. Not found. The 1 mm figure above is explicitly a method-selection threshold.
- Typical industry µm-level centerline acceptance values. The prior repo doc
  `docs/research/ROTARY_CALIBRATION_RESEARCH.md` lists σ < 0.005 mm / repeatability < 0.002 mm, but those
  figures are not attributed to a citable source there and are **not** verified here.
- ASME B5.54 clause-level content (paywalled; not read — see §5).

---

## 3. G31 probing macros vs the manual dial-indicator method

### (a) VERIFIED — from the Hurco SSE procedure transcript (in-repo)

| Program | Role (verbatim-backed) |
|---|---|
| `probe tool length G31_6` | calibrates absolute probe tool length; "It will slowly touch the gauge three times, and then a box will pop up with an updated tool length." |
| `probe sphere part0 G31_7` | "The probe will locate the center of the sphere, and you will store this as your Part Zero." |
| `probe deflections` | "measure your probe deflections offset values and calibrate the probe to positive and negative X and Y and negative Z directions on the sphere." |
| `manual probe G31_3_4` with **G313** live | "The control will probe the sphere for its current location and store the values in memory." "This will need to be run at a minimum of three positions." |
| same program with **G314** live | "change the line that contains G313 to a comment, and un-remark G314 below it… The control will calculate all three positions it stored before and give you a centerline value." |
| machine-specific automatic centerline NC | "The control will measure the sphere at five different angles for the B-axis and then calculate its centerline." |

Manual vs macro route, both verified from the same transcript: manually, sweep the sphere in X and Y until
the indicator reads zero through 360° and store machine position as Part Zero X/Y, then set the stylus ~15°
(almost flat), hunt the apex with Z corrections until no further Z change is needed, store machine Z and
subtract 12.7 mm. By macro, `G31_7` finds the sphere centre in one cycle, `G313`/`G314` accumulate rotary
stations and solve, and the automatic program probes 5 angles. Manual probing overrides, verbatim: "Make
sure your feed rate is set to 100% and that your rapid override value is between 1 and 9."

### (c) UNKNOWN

- Whether Hurco's dotted forms `G31.3` / `G31.4` are the same codes as the `G313` / `G314` lines inside
  the program named `G31_3_4`. Plausible but not confirmed from a Hurco manual page.
- Whether the intermediate points stored "in memory" by `G313` are exposed to the operator in any readable
  form. If they are not, an external per-trial log is the only place that data can live — which supports
  the repo's approach, but the premise is unverified.

---

## 4. Per-measurement schemas in comparable systems

### Haas — MRZP settings (a) VERIFIED

https://www.haascnc.com/service/codes-settings.type=setting.machine=mill.value=S255.html, verbatim:

> "Setting 255 defines the distance, in inches or millimeters, between the B tilt axis centerline and the
> X-Axis home position for a B/C axis UMC, or C rotary axis centerline and the X-Axis home position for an
> A/C axis trunnion. Use macro value #20255 to read the value of Setting 255."
>
> "NOTE — When touching off tools or working on the stationary table, make sure the tilt axis is at
> 0 degrees (A0 or B0)."

So Haas stores the rotary centre as **distance from a linear-axis HOME position** (settings 255/256/257 for
X/Y/Z per the pattern; 255 read directly above). The stored quantity is a *machine-referenced* offset, not
a probe deflection — the same class of quantity as `machine.x/y/z` in this repo's per-trial record. Haas
also pins the tilt axis at 0° for tool touch-off, i.e. the tool-length datum is only valid at a defined
rotary state — again a per-round condition.

**(c) UNKNOWN:** the Haas MRZP rough-set/finish-set *procedure* documents
(`.../how-to/mrzp-wips-offsets-settings---umc-750---ngc.html`, "MRZP A-C or B-C Axis Rough Set" PDF) are
Cloudflare-blocked, so the exact per-probe fields Haas asks a technician to record stay unverified.

### Renishaw AxiSet Check-Up — per-test recorded quantities (a) VERIFIED

Brochure H-5642-8300-05-A (URL above). Verbatim, the metrics recorded per test:

> "**Measured data** — The Axis centre point error is the total error between the nominal and actual
> measured pivot point. The Form error is the residual error after the data has been best-fitted to the
> axis component values. The Path error (test plane) is the total effect of all measured errors including
> axis centre point error and form error. The Alignment path error is the maximum deviation of the static
> axis."

Record/traceability model, same brochure, verbatim:

> "Data from the app can be exported as a CSV file for further analysis or for storage of historical data."
> "The Historical data screen allows the overall trend of results to be viewed for any machine. **Provided
> the calibration hardware is placed in the same position within the machine**, the Historical data
> function allows comparisons of machine performance to be made over time."
> "Data can be filtered by machine, date or axis."
> "**Calibrated test bar** — Ensures that AxiSet Check-Up measurements are traceable and comparable to the
> settings made by machine tool builders."

Field-level takeaways, all source-backed:

- per record: machine identity, date, axis under test, nominal vs actual centre point, form (residual)
  error, path error, alignment path error;
- the **artefact position is part of the record's validity** (history is only comparable if the sphere sits
  in the same place) — the direct analogue of this repo's `machine.x/y/z` base;
- a **calibrated tool/test bar** is what makes the numbers traceable — the direct analogue of
  `readings.tool_output`.

### Fanuc / Siemens kinematic calibration — (c) UNKNOWN

No vendor document read; not asserted. Third-party mentions of controller-specific probe templates appear
in `docs/research/ROTARY_CALIBRATION_RESEARCH.md` (FANUC 30i / Sinumerik 810), but no per-measurement field
list from Fanuc or Siemens was verified here.

---

## 5. Standards and papers that justify logging machine position + tool offset with the delta

### (a) VERIFIED — ISO 230-7:2015

https://www.iso.org/standard/56624.html (quoted in §2). Relevant points: rotary axes are "axes of
rotation… all having unintended motions in space as a result of multiple sources of errors"; the standard
covers "axis of rotation error motion" and "speed-induced axis shifts"; thermally induced axis shifts are
covered by ISO 230-3. Published 2015-05, corrected 2015-07, 72 pages, ISO/TC 39/SC 2, confirmed current in
2026.

Implication for the schema: because error motion and axis *shift* are the recognised failure modes, a
measurement is only meaningful with its state (position, datum, thermal condition) recorded alongside it.

### (a) VERIFIED — R-test (Weikert, CIRP Annals 2004)

S. Weikert, "R-Test, a New Device for Accuracy Measurements on Five Axis Machine Tools", CIRP Annals
Vol. 53 Issue 1 (2004) pp. 429–432, DOI 10.1016/S0007-8506(07)60732-X,
https://www.sciencedirect.com/science/article/abs/pii/S000785060760732X. Abstract, verbatim:

> "When rotary axes (rotary tables and/or swivelling axes) are used in combination with linear axes, **the
> position and the orientation of the rotary axes have to be known accurately**, because these parameters
> strongly influence the accuracy of the machined work piece. The new device measures X, Y, Z deviations of
> circular and spherical movements simultaneously on continuous paths. These deviations are used to
> calibrate parameter errors like backlash, positioning error, squareness, parallelism, etc. The
> uncertainty budget of the measurements is presented and **effects of thermal influences are shown**."

This is the canonical justification for the schema's shape: the measured quantity is a **3-component X/Y/Z
deviation tied to a commanded axis state**, and it is used to identify *parameters* (position/orientation
of the rotary axis) — exactly the TZ/AY/AZ identification problem. Cited 333 times per the publisher page.

### (a) VERIFIED, abstract level only — ISO 10791-6:2014 and R-test/ISO 230-7 linkage

- ISO 10791-6:2014, https://www.iso.org/standard/46440.html — "Test conditions for machining centres —
  Part 6", specifying "with reference to ISO 230‑1 and ISO 230‑4, certain kinematic tests for machining
  centres". This is where R-test-style rotary checks are standardised. Clause text not read.
- "Graphical presentation of error motions of rotary axes on a five-axis machine tool",
  https://www.sciencedirect.com/science/article/pii/S0890695512000442 — states "The majority of these
  previous works focused on the application of R-test to the calibration of **location errors** of rotary
  axes. In ISO 230-7, location errors…", confirming the R-test → ISO 230-7 location-error linkage.

### (a) VERIFIED — ASME B5.54: acceptance limits are *contractual*, not universal

ASME B5.54-2005 (R2020), "Methods for Performance Evaluation of Computer Numerically Controlled Machining
Centers", 188 pp.,
https://www.asme.org/codes-standards/find-codes-standards/b5-54-methods-performance-evaluation-computer-numerically-controlled-machining-centers
Description, verbatim:

> "This Standard establishes methodology for specifying and testing the performance of Computer Numerically
> Controlled (CNC) machining centers. In addition to clarifying the performance evaluation, this Standard
> facilitates performance comparisons between machines by unifying terminology, general machine
> classification, and **the treatment of environmental effects**. It provides a series of tests that should
> be used to perform acceptance testing (runoff) of new and reconditioned machines and could be used to
> verify continued capability of production machines, already in operation, through periodic testing.
> **The set of acceptance tests and the specification limits for machine conformance shall be the subject of
> contractual agreement between the Supplier and the User.**"

This settles the tolerance question at the standards level: there is no single mandated µm figure — limits
are agreed per machine — which is why configurable thresholds (not hard-coded ones) are the correct design.
Environmental-effect treatment being explicitly in scope reinforces §5's temperature point.
Clause-level text is paywalled and was not read.

### (c) UNKNOWN / UNVERIFIED

- Sphere-probing least-squares formulations: the algebraic/geometric circle-fit material in
  `docs/research/ROTARY_CALIBRATION_RESEARCH.md` is sound mathematics but is not cited to a standard here.
- Whether any standard **requires** logging tool offset alongside the deviation. What is verified is
  weaker and still sufficient: ISO 230-7 recognises axis shift as an error mode, Weikert requires accurate
  knowledge of rotary axis position/orientation, Renishaw requires a calibrated test bar for traceability
  and an unchanged artefact position for comparability, and Hurco derives the Z reference by subtracting a
  tool length from a stored machine position.

---

## ASSESSMENT OF THE IMPLEMENTED SCHEMA

Schema under review (`src/calibration/models.py`): per trial — `MachineBase{x,y,z}` (mm, bounded ±10 000),
`MasterData{TZ,AY,AZ}`, `Readings{tool_output,A1,A2,B1,B2}` (readings bounded ±100 mm, `tool_output ≥ 0`),
optional `g_value`, free-text `label`; `TrialRecord` adds `index`, `derived`, `quality`, `notes`,
`recorded_at`; `CalibrationRun` holds an unbounded ordered list with `replace`/`remove` and a monotonic
`next_index`.

**Verdict: defensible, and better justified than the source spreadsheets.** Specifically:

1. **Per-trial machine x/y/z is correct, not redundant.** Verified: WinMax's centerline fields are filled
   by "Store Machine Position" and the Z reference is literally `machine Z − gauge − tool length`; Haas
   stores MRZP as a distance from a linear-axis home; Renishaw's history is only comparable if the artefact
   position is unchanged. The base is part of the measurement, and in `hurco_trials.json` the datum moved
   three times inside one run. Recording it once per session would have been wrong.
2. **Per-trial `tool_output` is correct.** The Z chain subtracts a tool-length term (`B7 = B6 − B2` in the
   repo sheet; "subtract the height of the tool gauge and the length of the master reference tool" in the
   Hurco procedure). Renishaw's "calibrated test bar… ensures measurements are traceable" is the same
   idea. Swap the indicator and every Z number in the round moves.
3. **Separating `TZ` from `AY`/`AZ` matches Hurco's own field taxonomy** (Z-datum family vs A Centerline
   Y / A Centerline Z), and the solver's refusal to dump centerline error into TZ
   ([solver.py](/Users/xoxo/Documents/Projects/y2/src/calibration/solver.py)) is consistent with that
   split. TZ is a datum; AZ owns the halved difference.
4. **Unlimited trials is right.** Hurco requires ≥ 3 stations manually and 5 automatically; the repo's
   dataset ran 12 rounds over 4 days. Nothing in any source caps the count.
5. **Four readings (A1/A2/B1/B2 at 0/−90/+90/0) is the legitimate manual analogue** of the 3-point
   `G313` sequence, with A1↔B2 acting as the open/close drift check. It is the *minimum* credible form,
   not a generous one.

### Fields research suggests are missing

Ordered by strength of the supporting evidence.

1. **Rotary angle actually at each station (measured A/B/C, not assumed).** (a)-backed: WinMax insists
   "Ensure that the B-axis angle is at zero degree when measuring Z Table Offset, Offset Z, and Zero
   Calibration"; Haas warns "make sure the tilt axis is at 0 degrees (A0 or B0)" when touching off tools.
   The schema hard-codes 0/−90/+90/0 in docstrings and never records the angle, so a violated
   precondition is invisible after the fact. Strongest gap.
2. **Which axis / artefact position the round belongs to, per trial.** `rotary_axis` lives on the run, not
   the trial; sphere/indicator mounting position is not recorded at all. Renishaw makes artefact position
   a precondition of comparability ("Provided the calibration hardware is placed in the same position…").
3. **Tool/probe identity and which tool-length term `tool_output` is.** Hurco calibrates master reference
   tool length and probe tool length as separate quantities; one unlabelled `tool_output` cannot express
   which one, nor that the indicator was swapped.
4. **Temperature / thermal state and warm-up.** ISO 230-7 explicitly hands thermally induced axis shift to
   ISO 230-3, and Weikert presents thermal effects in the R-test uncertainty budget; Hurco requires linear
   thermal compensation **off** during the procedure, which makes the machine's thermal state a free
   variable that is currently unlogged.
5. **Whether thermal comp / relevant control modes were in the required state** (Tool Cal Mode = absolute,
   Rotary Axis ISO Standard = YES, thermal comp = NO). All (a)-verified preconditions; none capturable in
   the current record except as free text in `label`/`notes`.
6. **Nominal-vs-actual and a residual/form term per trial.** Renishaw records axis centre point error,
   form error, path error and alignment path error per test. The repo computes derived metrics into an
   untyped `derived`/`quality` dict; naming a residual/form field explicitly would align it with the one
   commercial schema that is documented.
7. **Operator and units.** Hurco mandates millimetres for the whole procedure and warns about inch→mm
   conversion of tool lengths. There is no `units` field; mm is implicit. Low risk inside one shop,
   real risk on import.

### Fields that research does **not** justify adding

- A per-trial least-squares sphere fit or ≥ 5 angular stations. Legitimate for the automatic macro route,
  but the manual 4-reading protocol is what this tool digitises, and Hurco itself sanctions the 3-point
  manual method for the coarse case.
- A fixed µm acceptance tolerance baked into the model. Renishaw's documented model is user-defined
  tolerances plus trend history, and ASME B5.54 states outright that "the specification limits for machine
  conformance shall be the subject of contractual agreement between the Supplier and the User". Keeping
  thresholds configurable (as `Thresholds` does) matches the standards better than hard-coding.

### Honest limits of this research

Haas's step-by-step MRZP procedure documents and the AxiSet quick-start guide were unreachable
(Cloudflare / captcha), ASME B5.54 and ISO clause texts are paywalled (abstract/description level only),
and no Hurco document states a numeric centerline acceptance tolerance. Claims carrying a URL are traceable
to it; anything about per-iteration paperwork inside Hurco's official procedure, and any µm-level acceptance
figure, remains (c) UNKNOWN and is asserted nowhere in this file.
