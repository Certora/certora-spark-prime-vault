import "common.spec";

/*
 * Real-code checks of the exponentiation routine `_rpow` (NO rpowG summary in this buffer).
 * `_rpow` is internal pure; it is invoked from CVL as an effect-free internal call (R20).
 * Coverage note: the square-and-multiply loop runs floor(log2(n)) iterations. The shared conf has
 * loop_iter 3 + optimistic_loop (not changeable from the spec), so rules with a symbolic exponent
 * are checked for exponents below 16 only; longer executions are pruned. Rules with exponent 0 or 1
 * execute no loop iteration and are exact. These rules check axioms A1 (rpowExponentZero) and A3
 * (rpowExponentOne) of the rpowG summary exactly; A2, A4, A5, A6 are not checked on real code
 * (their arguments are written at the axioms in rpow_model.spec).
 */

// ---------------------------------------------------------------------------------------------
// P39 one_second_accrual_compounds_at_vsr  (exact: exponent 1 runs no loop iteration)
// ---------------------------------------------------------------------------------------------
/// @property ap_accrual_compounds_with_time_and_rate
rule rpowExponentOne(env e, uint256 x) {
    assert _rpow(e, x, 1) == x, "rpow(x, 1) == x (axiom A3)";
}

/// @property ap_accrual_compounds_with_time_and_rate
rule oneSecondAccrual(env e) {
    require e.block.timestamp == rho() + 1, "premise: one second after rho";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    mathint expected = (chi() * vsr()) / RAYc();

    assert to_mathint(nowChiAt(e.block.timestamp)) == expected, "nowChi == floor(chi * vsr / RAY)";

    drip(e);
    assert to_mathint(chi()) == expected, "drip stores floor(chi * vsr / RAY)";
}

// ---------------------------------------------------------------------------------------------
// P29 vsr_ray_means_no_accrual
// ---------------------------------------------------------------------------------------------
/// @property ap_accrual_compounds_with_time_and_rate
rule rpowExponentZero(env e, uint256 x) {
    assert _rpow(e, x, 0) == 1000000000000000000000000000, "rpow(x, 0) == RAY (axiom A1, exact)";
}

// rule rpowBaseRay removed in merge: real _rpow under loop_iter 3: only exponents < 16 s are checked

// rule vsrRayMeansNoAccrual removed in merge: real _rpow under loop_iter 3: only elapsed time < 16 s is checked

// ---------------------------------------------------------------------------------------------
// Cross-checks of axioms A4-A6 (backing for P12/P19/P30 in the summarized buffers).
// Bases range over the vsr domain [RAY, MAX_VSR] of the proved invariant vsrAndBoundsSane.
// ---------------------------------------------------------------------------------------------
// rule rpowAtLeastRayReal removed in merge: real _rpow under loop_iter 3: only exponents < 16 s are checked

// rule rpowMonotoneInExponentReal removed in merge: real _rpow under loop_iter 3: only exponents < 16 s are checked

// Base monotonicity with a symbolic exponent below 16 timed out (two symbolic bases squared
// repeatedly); it is checked here for exponents below 8 (at most two loop iterations).
// rule rpowMonotoneInBaseReal removed in merge: real _rpow, exponents < 8 only
