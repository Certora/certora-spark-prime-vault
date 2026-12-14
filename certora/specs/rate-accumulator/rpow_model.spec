// Summary of the assembly square-and-multiply loop `_rpow` (threat_model.md:223-227).
// The real routine is a loop over the bits of the exponent; under the conf's
// `loop_iter 3` + `optimistic_loop` it would silently restrict block.timestamp - rho to < 16 s.
// It is therefore replaced by an uninterpreted, deterministic function rpowG(base, exp) with
// the axioms below. ASSUMPTIONS (properties of the real routine `_rpow`, src/SparkPrimeVault.sol:1099,
// the MakerDAO-style rpow). A1 and A3 are checked on the real code by rpowExponentZero /
// rpowExponentOne in real_rpow.spec. A2, A4, A5, A6 are NOT re-checked on real code (the real loop
// is cut at loop_iter 3); the arguments below are from the source.
//   Notation: mul(a, b) = (a * b + RAY/2) / RAY (the routine's rounded step), monotone in each
//   argument, mul(RAY, y) == y, and mul(a, b) >= a when b >= RAY. With x_1 = x and
//   x_{2^(i+1)} = mul(x_{2^i}, x_{2^i}), the routine returns z = the in-order mul-product of the
//   x_{2^i} for the set bits i of n (RAY for n == 0).
//   A1 exponent 0 -> RAY (any base, incl. base 0): z starts at RAY, no loop iteration.
//   A2 base RAY -> RAY (any exponent): mul(RAY, RAY) == RAY, so every factor and product is RAY.
//   A3 exponent 1 -> base: z starts at x, no loop iteration.
//   A4 base >= RAY -> result >= RAY: every x_{2^i} >= RAY, and mul of values >= RAY is >= RAY.
//   A5 base >= RAY -> non-decreasing in the exponent. Compare n and n + 1. Let n end in k one-bits
//      (bit k is 0). After bits 0..k, the run for n holds c_k = mul(..mul(x_1, x_2).., x_{2^(k-1)})
//      (RAY if k == 0), the run for n + 1 holds mul(RAY, x_{2^k}) == x_{2^k}. c_k <= x_{2^k} by
//      induction: c_1 = x <= mul(x, x) = x_2, and c_{j+1} = mul(c_j, x_{2^j}) <= mul(x_{2^j}, x_{2^j})
//      = x_{2^(j+1)}; for k == 0, RAY <= x. The higher bits are equal, so both runs multiply the
//      same factors in the same order into a smaller-or-equal z; mul is monotone in z. Chaining
//      n -> n + 1 gives n1 <= n2.
//   A6 RAY <= base1 <= base2 -> non-decreasing in the base: every x_{2^i} and every product is a
//      composition of monotone mul steps of the base.
//
// Overflow model: the real routine reverts when an intermediate product x_*x_ or z_*x_ (both
// RAY-scaled) reaches 2^256, i.e. when an intermediate power reaches ~2^256 / RAY. For base >= RAY
// every intermediate power is (up to rounding) at most the final result, so a real revert implies
// final result >= 2^256 / RAY / 2. The summary reverts exactly when rpowG(x, n) >= 2^255 / RAY
// (RPOW_REVERT_BOUND) and n >= 2, so it reverts whenever the real routine can.
// Excluded real successes: a result r in [2^255/RAY, 2^256/RAY), a compounded factor above ~5.8e22
// (more than ~75 years at MAX_VSR without a drip). nowChi()/drip then compute r * chi, which the
// real code completes for chi < 2^256 / r (a bound between RAY and 2 * RAY, so every chi below 1.0
// in RAY units, e.g. after an impairment); the summary reverts there instead. Under A-16
// (design.md:68, nowChi() <= 2^128) such a success also needs chi < 2^128 * RAY / r, about 5.9e15.
// Effect: every rule that evaluates nowChi()/drip() through this summary loses those success paths
// (the assertions after a non-@withrevert call are not checked on them; the revert-comparing and
// liveness rules accrualCastIsLossless, dripSetVSRCommute, priceViewsSameAfterDrip,
// sameBlockNowChiOnlyImpair, holderValueNeverFallsWithoutImpair, impairAccessAndPreconditions,
// impairRemainsPossible and setVSRRemainsPossible see a revert where the real code succeeds).
methods {
    function SparkPrimeVault._rpow(uint256 x, uint256 n) internal returns (uint256) => rpowCVL(x, n);
}

definition RPOW_REVERT_BOUND() returns mathint = 2^255 / 1000000000000000000000000000;

ghost rpowG(uint256, uint256) returns uint256 {
    axiom forall uint256 x. rpowG(x, 0) == 1000000000000000000000000000;
    axiom forall uint256 n. rpowG(1000000000000000000000000000, n) == 1000000000000000000000000000;
    axiom forall uint256 x. rpowG(x, 1) == x;
    axiom forall uint256 x. forall uint256 n.
        x >= 1000000000000000000000000000 => rpowG(x, n) >= 1000000000000000000000000000;
    axiom forall uint256 x. forall uint256 n1. forall uint256 n2.
        (x >= 1000000000000000000000000000 && n1 <= n2) => rpowG(x, n1) <= rpowG(x, n2);
    axiom forall uint256 x1. forall uint256 x2. forall uint256 n.
        (1000000000000000000000000000 <= x1 && x1 <= x2) => rpowG(x1, n) <= rpowG(x2, n);
}

function rpowCVL(uint256 x, uint256 n) returns uint256 {
    uint256 r = rpowG(x, n);
    if (r >= RPOW_REVERT_BOUND() && n >= 2) {
        revert("rpow overflow");
    }
    return r;
}

// Exact value nowChi() computes at timestamp t, before the uint192 narrowing.
function nowChiFormula(uint256 t) returns mathint {
    mathint c = chi();
    mathint r = rho();
    if (t > r) {
        return (rpowG(vsr(), assert_uint256(t - r)) * c) / RAYc();
    }
    return c;
}
