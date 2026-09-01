# Literature Evidence for Rotary Axis Centerline Calibration

This document presents retrieved evidence from the scientific literature on five critical questions for the statistical methodology used in the rotary-axis centerline calibration tool.

## 1. Sign and Station-Order Convention

The literature on rotary axis centerline identification reveals that sign ambiguity is a known but incompletely resolved problem. Chen et al. (2018) describe a method for identifying location errors of rotary axes on five-axis machine tools using a touch-trigger probe and a sphere, published in The International Journal of Advanced Manufacturing Technology (DOI: 10.1007/s00170-018-2863-3). Their approach uses a reference sphere to provide an absolute geometric anchor, but the paper does not explicitly address how station order affects the sign of the recovered offset.

The R-test methodology, extensively developed by Ibaraki and colleagues, provides a more robust framework. Hong and Ibaraki (2012) introduced a non-contact R-test with laser displacement sensors for error calibration of five-axis machine tools (Precision Engineering, DOI: 10.1016/j.precisioneng.2012.07.012). The R-test measures three-dimensional displacement of a precision sphere attached to the rotary table in the machine tool coordinate system. Ibaraki et al. (2018) extended this to identify rotary axis location errors under thermal influence (Precision Engineering, DOI: 10.1016/j.precisioneng.2018.08.005). The R-test inherently provides directional information because the displacement sensors are fixed in the machine coordinate frame, establishing an absolute reference direction.

Gao et al. (2023) provide a comprehensive review of machine tool calibration methods in the International Journal of Machine Tools and Manufacture (DOI: 10.1016/j.ijmachtools.2023.104017). While this review discusses measurement modeling and compensation extensively, it does not establish a universal convention for indicator sign or station order in dial-indicator-based methods. The absence of explicit sign conventions in the literature suggests this remains an operational detail left to the implementer.

**What this means for our tool:** The four-station measurement pattern with a repeated station (A1 at 0°, A2 at -90°, B1 at +90°, B2 at 0°) provides internal consistency checking through the drift term (B2-A1), but the literature does not provide a standard convention that guarantees the sign of AY and AZ is correct when stations are measured in reverse order. The tool's decomposition is mathematically self-consistent given a fixed station order, but users must verify the sign against a known-good reference or redundant measurement. The R-test literature suggests that an external reference (sphere center, machine coordinate frame) is the standard solution for resolving sign ambiguity.

## 2. Minimum Number of Positions and Observability

The question of how many measurement positions are required for rotary axis calibration is addressed in the kinematic calibration literature. Majarena et al. (2010) provide an overview of kinematic and calibration models for parallel mechanisms, examining how to measure, the number of sensors and necessary configurations, and the number of necessary parameters (Sensors, DOI: 10.3390/s101110256). They emphasize that the number of measurement configurations must exceed the number of unknown parameters for the system to be identifiable.

Zhang et al. (2022) present an analytical method to determine identifiable kinematic parameters for serial-robot calibration under various identification conditions (IEEE Access, DOI: 10.1109/access.2022.3181206). They analyze redundancy in robot kinematic parameter identification by examining the correlation between columns of the Jacobian matrix, determining which parameters can be uniquely recovered from a given measurement set. Their work demonstrates that parameter identifiability depends on both the number of measurements and the diversity of measurement configurations.

The machine tool calibration literature does not provide a universal minimum, but it does establish the principle that more measurement positions improve robustness. Ibaraki and Ota (2014) describe a machining test to calibrate rotary axis error motions, noting that the choice of measurement configurations affects the conditioning of the identification problem (International Journal of Machine Tools and Manufacture, DOI: 10.1016/j.ijmachtools.2014.07.005). Ibaraki and Okumura (2021) further demonstrate that multiple thermal states require multiple measurement sets to separate thermal from geometric errors (International Journal of Machine Tools and Manufacture, DOI: 10.1016/j.ijmachtools.2021.103702).

For the specific problem of rotary axis location (three parameters: TZ, AY, AZ), the literature suggests that while three independent measurements could theoretically identify three parameters, practical identification requires additional measurements to achieve acceptable uncertainty and to detect systematic errors. (Our inference.)

**What this means for our tool:** MIN_TEST_CASES=5 is a pragmatic minimum that provides two degrees of freedom for uncertainty estimation after fitting three parameters. The literature supports the use of redundant measurements (N > number of parameters) to improve robustness and enable statistical validation, but does not cite a specific minimum. The tool's requirement of at least five rounds is consistent with the principle that measurement redundancy is necessary for reliable uncertainty quantification, and the typical practice in the calibration literature is to use significantly more measurements than the minimum mathematical requirement.

## 3. Uncertainty Reporting

Uncertainty reporting in machine tool calibration has advanced significantly with the adoption of Monte Carlo methods as described in GUM Supplement 1. Sepahi-Boroujeni et al. (2020) present efficient uncertainty estimation of indirectly measured geometric errors of five-axis machine tools via Monte-Carlo validated GUM framework (Precision Engineering, DOI: 10.1016/j.precisioneng.2020.09.027). They demonstrate that for machine tool geometric error identification, the GUM framework (linear propagation) can be validated against Monte Carlo simulation, and that Monte Carlo methods are necessary when the relationship between input quantities and the measurand is strongly non-linear.

Los and Mayer (2018) applied adaptive Monte Carlo methods to five-axis machine tool calibration uncertainty estimation including thermal behavior (Precision Engineering, DOI: 10.1016/j.precisioneng.2018.02.011). Their work shows that Monte Carlo propagation properly accounts for correlations between error parameters that arise from the measurement configuration.

The Guide to the Expression of Uncertainty in Measurement (GUM), published by the Joint Committee for Guides in Metrology (JCGM 100:2008, DOI: 10.59161/jcgm100-2008e), establishes the framework for expanded uncertainty with coverage factor k. For a normal distribution, k=2 provides approximately 95% coverage. GUM Supplement 1 (JCGM 101:2008, DOI: 10.59161/jcgm101-2008) provides guidance on Monte Carlo propagation when the linear approximation underlying the GUM framework is inadequate.

The concept of the Birge ratio, used to detect inconsistency between measurements, appears in metrology applications. Possolo (2023) discusses measurement reproducibility and the Birge ratio in the context of assessing whether measured values exhibit dispersion in excess of what their uncertainties suggest (Statistical Science, DOI: 10.1214/23-sts899). The Birge ratio is the square root of the reduced chi-square statistic. When the Birge ratio significantly exceeds 1.0, it indicates that either the measurement uncertainties are underestimated or that there are unmodeled systematic effects. Standard practice is to inflate the reported uncertainty by the Birge ratio when it exceeds 1.0 to account for excess scatter.

Taylor (1994) provides NIST guidelines for evaluating and expressing uncertainty, establishing the use of expanded uncertainty U = k·u where u is the combined standard uncertainty and k is the coverage factor chosen to provide a desired level of confidence (NIST Technical Note 1297, DOI: 10.6028/nist.tn.1297).

**What this means for our tool:** The tool correctly implements expanded uncertainty reporting with k=2 for 95% confidence intervals. The use of reduced chi-square and Birge ratio to assess model adequacy is consistent with metrology best practice. CHI2_ACCEPTABLE range and BIRGE_INFLATION_THRESHOLD=1.0 align with the literature: reduced chi-square values far from 1.0 indicate model misspecification or underestimated uncertainties, and the Birge ratio provides a principled way to inflate uncertainties when data exhibit excess scatter. The GUM framework is appropriate for this application because the measurement model is linear in the fitted parameters.

## 4. Interval Coverage Under Small Samples

With only 5-12 measurement rounds, the question of whether least-squares confidence intervals achieve their nominal coverage is critical. DiCiccio and Efron (1996) provide a comprehensive survey of bootstrap confidence intervals, demonstrating that bootstrap methods can improve coverage accuracy over standard intervals, particularly for small samples (Statistical Science, DOI: 10.1214/ss/1032280214). They show that the standard interval θ̂ ± z^(α)·σ̂ can have actual coverage substantially different from the nominal level when the sample size is small or when the distribution of the estimator is not well-approximated by a normal distribution.

The Welch-Satterthwaite approximation for effective degrees of freedom is standard practice when combining uncertainty components with different degrees of freedom. The GUM (JCGM 100:2008) describes this approach in Section G.4, providing a formula for the effective degrees of freedom that accounts for the contribution of each uncertainty component. When the degrees of freedom are reduced below the nominal value (n - p for n observations and p parameters), the Student-t distribution with effective degrees of freedom should be used instead of the normal distribution.

For weighted least squares with potentially heterogeneous measurement uncertainties, the effective degrees of freedom can be substantially less than n - p. The tool's use of Student-t quantiles from _T_TABLE is consistent with this guidance when the degrees of freedom are appropriately calculated. However, the literature does not provide a closed-form expression for effective degrees of freedom in weighted least squares with estimated weights; Monte Carlo simulation (as in GUM Supplement 1) is the recommended approach for complex cases.

Arlot and Celisse (2010) survey cross-validation procedures for model selection, including leave-one-out cross-validation and its relationship to prediction error (Statistics Surveys, DOI: 10.1214/09-ss054). They demonstrate that cross-validation provides an estimate of prediction error that accounts for model complexity, but note that leave-one-out cross-validation can be computationally expensive and can exhibit high variance in small samples.

**What this means for our tool:** The use of Student-t quantiles instead of normal quantiles for small samples is correct and consistent with standard practice. However, the effective degrees of freedom calculation should account for the weighted least-squares structure and the estimation of scale parameters. LOO_RATIO_LIMIT=3.0 for the PRESS-based leave-one-out validation is a heuristic threshold; the literature does not provide a universal cutoff, but the principle of detecting outliers via prediction error is well-established. For 5-12 rounds, bootstrap methods or Monte Carlo simulation would provide more accurate coverage, but the Student-t approach with appropriate degrees of freedom is a reasonable approximation given computational constraints.

## 5. Robust Fitting and Variance Correction

When robust estimation methods such as Huber M-estimation are used, the residual variance estimator must be corrected to avoid deflation. Huber M-estimators down-weight outliers by applying weights that decrease as the scaled residual increases beyond a threshold (typically HUBER_K=1.345 for 95% efficiency relative to least squares under normality). However, the variance estimate based on weighted residuals is biased downward because the weights are data-dependent.

The consistency correction for M-estimators is described in the robust statistics literature. Cook and Weisberg (1984) provide a comprehensive treatment of residuals and influence in regression, including the properties of robust regression estimators (published as "Residuals and Influence in Regression," citation count 2659, DOI: 10.2307/1269506). They discuss iteratively reweighted least squares (IRLS) algorithms for M-estimation and the need for scale estimation.

The standard approach is to estimate the scale parameter σ using a robust estimator such as the median absolute deviation (MAD) scaled by a consistency factor, or by iterating between estimating the regression parameters and estimating the scale. The asymptotic variance of the M-estimator depends on both the influence function and the Fisher information, and requires a correction factor that depends on the weight function and the error distribution.

Coleman et al. (1980) describe a system of subroutines for iteratively reweighted least squares, including eight weight functions and guidelines for variance estimation (ACM Transactions on Mathematical Software, DOI: 10.1145/355900.355905). They note that the variance estimate must account for the down-weighting of residuals to provide statistically valid inference.

**What this means for our tool:** If the tool implements Huber M-estimation or any robust fitting method, the residual variance σ² used for uncertainty propagation must include a consistency correction factor. Without this correction, confidence intervals will be too narrow (anti-conservative) because the variance is underestimated. The literature does not provide a single universal correction factor—it depends on the specific weight function and the assumed error distribution. For Huber weighting with HUBER_K=1.345, the consistency factor under normality is approximately 1.0 to 1.1, but if outliers are present, the effective correction can be larger. The tool should either apply a theoretically derived correction factor or use bootstrap/Monte Carlo methods to estimate the variance empirically.

## Verified Citations

1. Chen, Y.-T., More, P., & Liu, C.-S. (2018). Identification and verification of location errors of rotary axes on five-axis machine tools by using a touch-trigger probe and a sphere. *The International Journal of Advanced Manufacturing Technology*. DOI: 10.1007/s00170-018-2863-3

2. Hong, C., & Ibaraki, S. (2012). Non-contact R-test with laser displacement sensors for error calibration of five-axis machine tools. *Precision Engineering*. DOI: 10.1016/j.precisioneng.2012.07.012

3. Ibaraki, S., Inui, H., Hong, C., Nishikawa, S., & Shimoike, M. (2018). On-machine identification of rotary axis location errors under thermal influence by spindle rotation. *Precision Engineering*. DOI: 10.1016/j.precisioneng.2018.08.005

4. Ibaraki, S., & Ota, Y. (2014). A machining test to calibrate rotary axis error motions of five-axis machine tools and its application to thermal deformation test. *International Journal of Machine Tools and Manufacture*. DOI: 10.1016/j.ijmachtools.2014.07.005

5. Ibaraki, S., & Okumura, R. (2021). A machining test to evaluate thermal influence on the kinematics of a five-axis machine tool. *International Journal of Machine Tools and Manufacture*. DOI: 10.1016/j.ijmachtools.2021.103702

6. Gao, W., Ibaraki, S., Donmez, M.A., Kono, D., Mayer, J.R.R., & Chen, Y.-L. (2023). Machine tool calibration: Measurement, modeling, and compensation of machine tool errors. *International Journal of Machine Tools and Manufacture*. DOI: 10.1016/j.ijmachtools.2023.104017

7. Majarena, A.C., Santolaria, J., Samper, D., & Aguilar Martín, J.J. (2010). An Overview of Kinematic and Calibration Models Using Internal/External Sensors or Constraints to Improve the Behavior of Spatial Parallel Mechanisms. *Sensors*. DOI: 10.3390/s101110256

8. Zhang, Y., Guo, J., & Li, X. (2022). Study on Redundancy in Robot Kinematic Parameter Identification. *IEEE Access*. DOI: 10.1109/access.2022.3181206

9. Sepahi-Boroujeni, S., Mayer, J.R.R., & Khameneifar, F. (2020). Efficient uncertainty estimation of indirectly measured geometric errors of five-axis machine tools via Monte-Carlo validated GUM framework. *Precision Engineering*. DOI: 10.1016/j.precisioneng.2020.09.027

10. Los, A., & Mayer, J.R.R. (2018). Application of the adaptive Monte Carlo method in a five-axis machine tool calibration uncertainty estimation including the thermal behavior. *Precision Engineering*. DOI: 10.1016/j.precisioneng.2018.02.011

11. JCGM 100:2008. Evaluation of measurement data — Guide to the expression of uncertainty in measurement. DOI: 10.59161/jcgm100-2008e

12. JCGM 101:2008. Evaluation of measurement data — Supplement 1 to the "Guide to the expression of uncertainty in measurement" — Propagation of distributions using a Monte Carlo method. DOI: 10.59161/jcgm101-2008

13. Possolo, A. (2023). Tracking Truth Through Measurement and the Spyglass of Statistics. *Statistical Science*. DOI: 10.1214/23-sts899

14. Taylor, B.N. (1994). Guidelines for evaluating and expressing the uncertainty of NIST measurement results. NIST Technical Note 1297. DOI: 10.6028/nist.tn.1297

15. DiCiccio, T.J., & Efron, B. (1996). Bootstrap confidence intervals. *Statistical Science*. DOI: 10.1214/ss/1032280214

16. Arlot, S., & Celisse, A. (2010). A survey of cross-validation procedures for model selection. *Statistics Surveys*. DOI: 10.1214/09-ss054

17. Cook, R.D., & Weisberg, S. (1984). Residuals and Influence in Regression. *Technometrics*. DOI: 10.2307/1269506

18. Coleman, D.E., Holland, P.W., Kaden, N., Klema, V., & Peters, S.C. (1980). A System of Subroutines for Iteratively Reweighted Least Squares Computations. *ACM Transactions on Mathematical Software*. DOI: 10.1145/355900.355905

## Not Settled by the Literature

1. **Station order and sign convention for dial-indicator centerline measurement.** While the R-test literature establishes that an external reference frame resolves sign ambiguity, there is no published standard convention for dial-indicator-based methods that specifies the order of station measurement or a procedure to verify the sign of recovered offsets without an independent reference. The tool's mathematical decomposition is self-consistent but cannot guarantee absolute sign correctness without external validation.

2. **Specific minimum number of measurement rounds for three-parameter rotary axis location identification.** The kinematic calibration literature establishes that N > p (more measurements than parameters) is necessary, and that redundancy improves robustness, but no source specifies a minimum sample size for this particular problem. MIN_TEST_CASES=5 is pragmatic but not rigorously justified by retrieved literature.

3. **Threshold values for trust checks.** The literature supports the use of reduced chi-square, Birge ratio, and cross-validation diagnostics as model adequacy checks, but does not provide universal threshold values. The tool's CHI2_ACCEPTABLE=(0.6, 5.0), BIRGE_INFLATION_THRESHOLD=1.0, REPRODUCIBILITY_RATIO_LIMIT=2.0, and LOO_RATIO_LIMIT=3.0 are reasonable but not derived from a published standard specific to rotary axis calibration.

4. **Effective degrees of freedom for weighted least squares with heterogeneous estimated weights.** The Welch-Satterthwaite approximation is standard for combining independent uncertainty components, but the literature does not provide a closed-form expression for effective degrees of freedom when weights are estimated from the same data used for fitting and when the variance structure is heterogeneous. Monte Carlo simulation is the recommended general approach, but this is computationally intensive.

5. **Consistency correction factor for Huber M-estimator residual variance in this application.** While the robust statistics literature establishes that a consistency correction is necessary, the specific correction factor depends on the weight function, the threshold parameter (HUBER_K), and the true error distribution. The literature does not provide a universal correction factor applicable across all measurement scenarios; empirical bootstrap or Monte Carlo methods are the general solution.
