"""The operator-facing verdict: what the numbers mean and what to do next.

Depends on nothing in this package.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence


def _verdict(
    consistency: Dict[str, Any],
    components: Dict[str, Any],
    cross_validation: Dict[str, Any],
    tool_diagnostics: Dict[str, Any],
    outliers: Sequence[int],
    inconsistent: bool,
    dof: int,
    convention: Dict[str, Any],
    effective_dof: int,
    signs: Dict[str, Any],
    lock_diagnostics: Optional[Dict[str, Dict[str, Any]]] = None,
    lock_f_test: Optional[Dict[str, Any]] = None,
    dual_fit: Optional[Dict[str, Any]] = None,
    serial: Optional[Dict[str, Any]] = None,
    loaded_bracket: Optional[Dict[str, Any]] = None,
    station_angles: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """One plain-language answer to "can I trust this?", with the reasons.

    Deliberately conservative: any failing check pulls the grade down.  A tool that
    says "good" while one of its own checks is red is worse than no tool, because
    the operator stops reading the detail.

    `lock_diagnostics` and `lock_f_test` are part of that promise.  Neither used to
    be passed in at all, so the one situation this tool exists to prevent -- keying
    a confidently wrong number into a control -- was the one it could not see:
    three axes locked 300 microns from what the readings said graded "trustworthy",
    8 of 8, with zero-width intervals, because a locked axis is never fitted and so
    contributes no scatter for the other checks to notice.

    A check that cannot be assessed reads as "not assessed" and does not count as
    passed.  The same defect had chi2/dof unavailable (every axis locked leaves no
    free rows) counting towards "8 of 8", which is how a green headline sat on top
    of a fit that had tested nothing.
    """
    locks = lock_diagnostics or {}
    disagreeing = sorted(
        name for name, entry in locks.items() if entry.get("agrees") is False
    )
    joint = lock_f_test or {}
    dual = dual_fit or {}
    correlation = serial or {}
    bracket = loaded_bracket or {}
    stations = station_angles or {}

    checks: List[Dict[str, Any]] = [
        {
            # Listed first on purpose.  A flipped sign fails five of the checks
            # below with statistics in the tens of thousands, none of which names
            # the cause; this one does, and the headline promotes it.
            "name": "Signs agree across the set",
            "pass": bool(signs["consistent"]),
            "detail": signs["note"],
            "statistic": (
                "one sign per axis"
                if signs["consistent"]
                else "sign disagreement on " + ", ".join(signs["suspect_axes"])
            ),
        },
        {
            "name": "Scatter matches repeatability",
            "pass": bool(consistency["consistent"]),
            # Unavailable is not the same as satisfied.  With every axis locked there
            # are no free rows, so chi2/dof cannot be formed at all -- and this used
            # to be counted among the checks that passed.
            "assessed": consistency["reduced_chi_square"] is not None,
            "detail": consistency["reading"],
            "statistic": (
                f"chi2/dof = {consistency['reduced_chi_square']:.2f}"
                if consistency["reduced_chi_square"] is not None
                else "not assessed"
            ),
        },
        {
            "name": "Rounds agree with each other",
            "pass": bool(components["stable"]),
            "assessed": components["ratio"] is not None,
            "detail": components["reading"],
            "statistic": (
                f"reproducibility / repeatability = {components['ratio']:.1f}"
                if components["ratio"] is not None
                else "not assessed"
            ),
        },
        {
            # Sits next to "rounds agree with each other" because it answers the
            # question that one CANNOT: whether the rounds are independent.  Two
            # rounds can agree beautifully and still be worthless as a pair, if
            # they agree because they share the same drift rather than because they
            # both found the truth.  See `_serial_correlation` for the measurement
            # showing the reproducibility ratio moves the WRONG WAY under serial
            # correlation, which is why this cannot be folded into that check.
            "name": "Rounds are independent of each other",
            "pass": bool(correlation.get("independent", True)),
            "assessed": bool(correlation.get("assessed", False)),
            "detail": correlation.get(
                "reading", "round-to-round independence not assessed"
            ),
            "statistic": (
                f"lag-1 correlation {correlation['lag1']:+.2f}, "
                f"{correlation['effective_rounds']:.1f} effective rounds"
                if correlation.get("assessed")
                and correlation.get("lag1") is not None
                else "no round-to-round scatter to test"
                if correlation.get("assessed")
                else "not assessed"
            ),
        },
        {
            "name": "Answer survives dropping a round",
            "pass": bool(cross_validation.get("trustworthy", True)),
            "assessed": cross_validation.get("ratio") is not None,
            "detail": cross_validation.get("reading", ""),
            "statistic": (
                f"predicts held-out round to {cross_validation['ratio']:.1f}x noise"
                if cross_validation.get("ratio") is not None
                else "not assessed"
            ),
        },
        {
            "name": "Tool geometry held still",
            "pass": not tool_diagnostics.get("correlated", False)
            and not tool_diagnostics.get("out_of_tolerance"),
            # No `assessed` flag: an R that did not move IS this check passing on its
            # merits, not a check that could not be run.  The question is whether the
            # tool geometry held still, and an unvarying reading answers it directly.
            # Only the correlation STATISTIC needs R to have moved, which is what the
            # wording below distinguishes.
            "detail": (
                "the reference tool reading tracks the common mode, so TZ is "
                "carrying tool error"
                if tool_diagnostics.get("correlated")
                else "the tool reading is consistent across the set"
            ),
            "statistic": (
                f"r = {tool_diagnostics['correlation_with_common_mode']:+.2f}"
                if tool_diagnostics.get("correlation_with_common_mode") is not None
                and tool_diagnostics.get("spread_resolvable")
                else "R moved less than the indicator resolves"
                if tool_diagnostics.get("correlation_with_common_mode") is not None
                else "R did not vary"
            ),
        },
        {
            # Sits immediately after the tool check because it answers the question
            # that one CANNOT: whether a systematic error is present at all.  Every
            # other check above is built on SCATTER -- chi2/dof, reproducibility,
            # independence, leave-one-out -- and a repeatable bias produces none of
            # it.  Adding a 30 um tool error, a 50 um eccentric feature or a 0.2
            # degree stop error to one set moves the answer by 30, 50 and 174
            # microns while changing every statistic above by less than 0.05.  See
            # LOADED_BRACKET_SIGMA for the measurement and the algebra: the design
            # is block-diagonal, so a constant mode bias shifts the target and the
            # fitted value together and cancels out of every residual exactly.
            #
            # A failure, not a note.  This is the state in which the tool certifies
            # an answer nothing was measured at, which is the same class of defect
            # as a wrong lock: silent by construction, and it scraps a part.
            "name": "Answer sits inside the values actually tried",
            "pass": bool(bracket.get("within_tried_range", True)),
            # Unassessable only when every axis is LOCKED, since a locked axis was
            # never fitted and so cannot have been displaced by a bias.  An axis
            # that was never varied is still assessed: its loaded range is a single
            # point, and an answer more than dial noise away from it is a
            # correction nothing corroborates.  See LOADED_BRACKET_LEVERAGE_MIN.
            "assessed": bool(bracket.get("assessed", False)),
            "detail": bracket.get(
                "reading", "the loaded values do not form a range to compare against"
            ),
            "statistic": (
                f"{bracket['worst_axis']} sits "
                f"{bracket['by_axis'][bracket['worst_axis']]['outside_by'] * 1000:.0f} "
                f"um outside the loaded range "
                f"({bracket['worst_outside_sigma']:.1f}x mode noise, "
                f"limit {bracket.get('limit', 0.0):.1f}x)"
                if bracket.get("assessed")
                and bracket.get("axes_outside")
                and bracket.get("worst_axis")
                else f"inside the loaded range on "
                f"{len(bracket.get('axes_assessed') or [])} axis(es)"
                if bracket.get("assessed")
                else "not assessed"
            ),
        },
        {
            # The mode algebra is only valid at 0/-90/+90, and models.py already
            # records and validates the angle actually showing on the control per
            # station -- nothing downstream ever read the result, so a violated
            # precondition reached the operator as silence.  A stop error lands
            # wholly on the common and symmetry modes (TZ and AY) and leaves the
            # differential untouched, scaled by the lever arm: 0.2 degrees is 87 um
            # at 50 mm and 349 um at 200 mm.  Repeatable, so invisible above.
            "name": "Stations probed on 0/-90/+90",
            "pass": bool(stations.get("on_station", True)),
            # No `assessed` flag, matching "Tool geometry held still" directly
            # above: an angle recorded ON station IS this check passing on its
            # merits, not a check that could not be run.  `Readings.angles`
            # defaults to the nominal set, so every round carries an answer to
            # "what angle was this station probed at" -- the default is the
            # procedure's own precondition, which both Hurco and Haas state as a
            # hard requirement rather than an optional field.
            #
            # Flagging the default as unassessed was tried first and reverted: no
            # payload in this repo records angles, so every set became provisional
            # on a check that had found nothing wrong, IDEAL trust went to 0.0%,
            # and the tool stopped certifying anything at all.  A tool that never
            # certifies is one the operator stops reading, which is the failure
            # this grade policy exists to avoid.  `station_angles.assessed` in the
            # payload still distinguishes a recorded departure from the default,
            # for anyone who wants to know which they are looking at.
            "detail": stations.get(
                "reading", "the rotary angle per station was not recorded"
            ),
            "statistic": (
                f"worst {stations['worst_deviation_deg']:.2f} deg off nominal on "
                f"test case(s) "
                + ", ".join(str(p) for p in stations.get("rounds_off_station", []))
                + f", about {stations.get('implied_bias_um', 0.0):.0f} um at "
                f"{stations.get('lever_arm_mm', 0.0):.0f} mm"
                if stations.get("rounds_off_station")
                else f"every recorded angle within "
                f"{stations.get('tolerance_deg', 0.0)} deg of nominal"
                if stations.get("assessed")
                else "not assessed"
            ),
        },
        {
            # A failure, not a warning.  This is the one state in which a
            # 300-micron error is reported as exact, so it must pull the grade
            # down like any other red check.  See CONVENTION_LEVERAGE_MIN.
            "name": "Convention self-checkable",
            "pass": bool(convention["self_verifying"]),
            "detail": convention["note"],
            "statistic": (
                f"loaded spread = {convention['leverage_ratio']:.1f}x noise"
            ),
        },
        {
            # Dual-fit: d -> -d (swap A2/B1). Only assessed when there is
            # enough leverage to see the flip and signs are not already broken.
            # See DUAL_FIT_SSR_RATIO_THRESHOLD and CONVENTION_LEVERAGE_MIN.
            "name": "Differential sign not inverted",
            "pass": not dual.get("flagged", False),
            "assessed": bool(dual.get("assessed", False)),
            "detail": dual.get("note", "differential sign test not assessed: insufficient leverage"),
            "statistic": (
                f"SSR ratio {dual['ssr_ratio']:.2f}, r={dual['correlation']:.2f}"
                if dual.get("assessed") and dual.get("ssr_ratio") is not None and dual.get("correlation") is not None
                else f"SSR ratio {dual['ssr_ratio']:.2f}"
                if dual.get("assessed") and dual.get("ssr_ratio") is not None
                else f"r={dual['correlation']:.2f}"
                if dual.get("assessed") and dual.get("correlation") is not None
                else "not assessed"
            ),
        },
        {
            "name": "No round contradicts the rest",
            "pass": not inconsistent and not outliers,
            "detail": (
                "most rounds disagree with each other"
                if inconsistent
                else f"test case(s) {', '.join(str(p) for p in outliers)} were down-weighted"
                if outliers
                else "every round agrees with the fit"
            ),
            "statistic": (
                "set-level disagreement"
                if inconsistent
                else f"{len(outliers)} flagged"
            ),
        },
        {
            # Judged on the EFFECTIVE dof, not the fit's row count.  Each round
            # contributes three rows but only one reading of its own noise, and
            # duplicated rounds contribute none, so the fit's 3N - 3 overstates
            # what is available to estimate an interval from.
            "name": "Enough spare data to judge the fit",
            "pass": effective_dof > 0,
            "detail": (
                "the fit has redundancy to estimate uncertainty from"
                if effective_dof > 0
                else "no independent spare information, so the intervals are not "
                "meaningful: take more rounds that differ from each other"
            ),
            "statistic": (
                f"{effective_dof} effective degrees of freedom "
                f"({dof} fitted rows)"
            ),
        },
    ]

    # Only when something is actually locked.  An unlocked fit should not carry a
    # check that can never fail -- that would dilute "8 of 8" into noise.
    if locks:
        agreeing = [
            name for name, entry in locks.items() if entry.get("agrees") is not False
        ]
        # The joint F test fails the same check as the per-axis t tests.  With one
        # lock the two are the same test (F = t^2, see _lock_f_test), and with two or
        # more the F test is the one that catches a pair which each look individually
        # tolerable while the pair does not.  Either red fails the check.
        joint_rejects = joint.get("statistic") is not None and not joint.get(
            "acceptable", True
        )
        checks.append(
            {
                # A failure, not a note.  A wrong lock is silent by construction:
                # the axis is held exactly where it was pinned, so it shifts
                # nothing, widens nothing, and every other check on this list can
                # pass while the answer is hundreds of microns out.
                "name": "Locked axes agree with the readings",
                "pass": not disagreeing and not joint_rejects,
                "detail": (
                    "the readings disagree with the value pinned on "
                    + ", ".join(disagreeing)
                    + ": either the lock is wrong or the setup moved, so unlock and "
                    "re-fit before keying anything in"
                    if disagreeing
                    else joint.get(
                        "verdict", "the locked values do not fit the readings"
                    )
                    if joint_rejects
                    else "every locked axis matches what the readings alone say"
                ),
                "statistic": (
                    ", ".join(
                        f"{name} off by "
                        f"{abs(locks[name]['difference']) * 1000:.1f} um"
                        for name in disagreeing
                    )
                    if disagreeing
                    else f"F = {joint['statistic']:.1f} against a limit of "
                    f"{joint.get('limit', 0.0):.1f}"
                    if joint_rejects
                    else f"{len(agreeing)} lock(s) confirmed by the data"
                ),
            }
        )

    # Anything that did not say otherwise was assessed.  Only the checks that can
    # genuinely go unmeasured carry the flag.
    for check in checks:
        check.setdefault("assessed", True)

    failed = [check for check in checks if not check["pass"]]
    # A check that could not be assessed is neither a pass nor a failure: it does not
    # pull the grade down on its own, but it must not be counted as evidence FOR the
    # answer either.  "8 of 8 checks passed" over a fit where two of them could not
    # be formed is exactly the false confidence this module is built to refuse.
    unassessed = [
        check for check in checks if check["pass"] and not check["assessed"]
    ]

    if not failed and not unassessed:
        grade = "trustworthy"
        headline = "This answer is supported by the data"
        detail = (
            "Every consistency check passed. Key the values into the control and "
            "confirm with one verification round against the prediction interval."
        )
    elif not failed:
        # Nothing red, but not everything could be measured.  Provisional rather than
        # trustworthy: the checks that did run agree with the answer, and the ones
        # that could not run have not cleared it.
        grade = "provisional"
        listed = ", ".join(check["name"].lower() for check in unassessed)
        headline = f"Usable, but {len(unassessed)} check(s) could not be assessed"
        detail = (
            f"Nothing in the data contradicts this answer, but {listed} could not be "
            f"evaluated on what was entered, so the set is not fully self-checking. "
            f"Use the externally consistent error bars when deciding."
        )
    elif len(failed) == 1:
        grade = "provisional"
        headline = f"Usable, with one reservation: {failed[0]['name'].lower()}"
        detail = (
            f"{failed[0]['detail'].capitalize()}. The fitted values are still the "
            f"best estimate from what was entered, but use the wider (externally "
            f"consistent) error bars when deciding."
        )
    elif disagreeing and signs["consistent"]:
        # A wrong lock owns the headline for the same reason a flipped sign does: it
        # is a number the operator typed, not a fault in the machine, and it is
        # fixable in one edit.  Without this the headline read "2 checks failed" and
        # went on to blame round-to-round agreement -- which does fail, but only
        # BECAUSE the locked axes are holding every round 300 microns off.  Naming
        # scatter there sends an operator to re-probe a setup that is fine.
        grade = "not trustworthy"
        listed = ", ".join(disagreeing)
        headline = f"Check the locked value on {listed}: the readings disagree"
        worst = max(
            (abs(locks[name]["difference"]) for name in disagreeing), default=0.0
        )
        detail = (
            f"The readings put {listed} up to {worst * 1000:.0f} um from where they "
            f"were pinned. A locked axis is held exactly, so the fit cannot correct "
            f"it and cannot warn you through the error bars -- they come back at "
            f"zero width. Unlock and re-fit to see what the data want. The other "
            f"{len(failed) - 1} failed check(s) are downstream of the same locks."
        )
    elif not signs["consistent"]:
        # A sign disagreement is a data-entry fault, not a measurement one, and it
        # invalidates every statistic computed after it.  So it owns the headline
        # instead of being one of "5 checks failed" -- the operator needs to fix a
        # cell and press calculate again, not question their indicator.
        grade = "not trustworthy"
        rows = sorted({
            position
            for name in signs["suspect_axes"]
            for position in signs["by_axis"][name]["rounds_to_check"]
        })
        listed = ", ".join(str(position) for position in rows)
        headline = (
            "Check the sign on test case "
            + listed
            + f": {', '.join(signs['suspect_axes'])} disagrees with the rest"
        )
        detail = (
            signs["note"]
            + f" The other {len(failed) - 1} failed check(s) are consequences of "
            f"the same entry, so they will clear once the sign is corrected."
        )
    else:
        grade = "not trustworthy"
        headline = f"Do not key these values in yet: {len(failed)} checks failed"
        detail = (
            "The readings do not support a confident answer. "
            + " ".join(f"{check['name']}: {check['detail']}." for check in failed[:3])
        )

    # No separate "cap the grade when the geometry cannot check itself" block here,
    # and deliberately so.  "Convention self-checkable" above is pass: False in
    # exactly that state, which puts an entry in `failed`, and a trustworthy grade
    # requires `failed` to be empty -- so such a set has already been graded
    # provisional or worse by the branches above and any cap is unreachable by
    # construction.  One that existed was dead code duplicating this decision, and
    # a duplicated rule is one that drifts.  See
    # TestDualFitSignGate.test_a_non_self_verifying_set_can_never_grade_trustworthy.

    return {
        "grade": grade,
        "headline": headline,
        "detail": detail,
        "checks": checks,
        # Passed counts only the checks that were actually assessed, so the "N of M"
        # the UI prints can no longer be inflated by checks that never ran.
        "checks_passed": len(checks) - len(failed) - len(unassessed),
        "checks_total": len(checks),
        "checks_unassessed": len(unassessed),
    }
