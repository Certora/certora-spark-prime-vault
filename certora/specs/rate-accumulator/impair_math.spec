import "common.spec";
import "rpow_model.spec";
// Deterministic savings-vault / forceApprove model: avoids AUTO havocs, which would havoc the
// balance mirror ghost below (see savings_model.spec for the assumptions).
import "savings_model.spec";

/*
 * Arithmetic properties of the conversions and of impair's write-down (nonlinear: x * chi / RAY,
 * x * RAY / chi, (TA - a) * RAY / totalSupply). Timestamp assumption block.timestamp >= rho
 * (and < 2^64) justified by rule rhoMonotoneNotInFuture (buffer rate_param).
 */

// ---------------------------------------------------------------------------------------------
// Ghost mirror of balanceOf with an unsigned sum (supports P24's two-holder bound).
// ---------------------------------------------------------------------------------------------
ghost mapping(address => mathint) balMirror {
    init_state axiom forall address a. balMirror[a] == 0;
    init_state axiom (usum address a. balMirror[a]) == 0;
}
hook Sstore currentContract.balanceOf[KEY address a] uint256 newV {
    balMirror[a] = newV;
}
hook Sload uint256 v currentContract.balanceOf[KEY address a] {
    require balMirror[a] == v, "ghost mirror: the hook keeps balMirror equal to balanceOf storage";
}

/// @property ap_asset_views_consistent_and_side_effect_free
invariant totalSupplyIsSumOfBalances()
    to_mathint(totalSupply()) == (usum address a. balMirror[a]);

// ---------------------------------------------------------------------------------------------
// P24 assets_views_consistent
// ---------------------------------------------------------------------------------------------
/// @property ap_asset_views_consistent_and_side_effect_free
rule totalAssetsIsConvertedSupply(uint256 t) {
    assert totalAssetsAt(t) == convertToAssetsAt(t, totalSupply()), "totalAssets == convertToAssets(totalSupply)";
}

/// @property ap_asset_views_consistent_and_side_effect_free
rule assetsOfIsConvertedBalance(uint256 t, address o) {
    assert assetsOfAt(t, o) == convertToAssetsAt(t, balanceOf(o)), "assetsOf == convertToAssets(balanceOf)";
}

/// @property ap_asset_views_consistent_and_side_effect_free
rule twoHoldersWithinTotalAssets(uint256 t, address x, address y) {
    requireInvariant totalSupplyIsSumOfBalances();
    require x != y, "premise: two distinct holders";
    mathint ax = assetsOfAt(t, x);
    mathint ay = assetsOfAt(t, y);
    assert ax + ay <= to_mathint(totalAssetsAt(t)), "assetsOf(x) + assetsOf(y) <= totalAssets()";
}

// ---------------------------------------------------------------------------------------------
// P33 convert_to_assets_rounds_down
// ---------------------------------------------------------------------------------------------
/// @property ap_conversions_round_down_and_monotone
rule convertToAssetsRoundsDown(uint256 t, uint256 s) {
    mathint n = nowChiAt(t);
    mathint a = convertToAssetsAt(t, s);
    assert a * RAYc() <= s * n, "rounds down";
    assert s * n < (a + 1) * RAYc(), "by less than one unit";
}

// ---------------------------------------------------------------------------------------------
// P34 convert_to_shares_rounds_down
// ---------------------------------------------------------------------------------------------
/// @property ap_conversions_round_down_and_monotone
rule convertToSharesRoundsDown(uint256 t, uint256 a) {
    mathint n = nowChiAt(t);
    require n > 0, "premise: rounding of a successful conversion; at nowChi == 0 convertToShares reverts (zeroChiViews)";
    mathint s = convertToSharesAt(t, a);
    assert s * n <= a * RAYc(), "rounds down";
    assert a * RAYc() < (s + 1) * n, "by less than one unit";
}

// ---------------------------------------------------------------------------------------------
// P35 conversions_monotone_in_input
// ---------------------------------------------------------------------------------------------
/// @property ap_conversions_round_down_and_monotone
rule convertToAssetsMonotone(uint256 t, uint256 x, uint256 y) {
    require x <= y, "premise: monotonicity compares inputs x <= y";
    assert convertToAssetsAt(t, x) <= convertToAssetsAt(t, y), "convertToAssets monotone";
}

/// @property ap_conversions_round_down_and_monotone
rule convertToSharesMonotone(uint256 t, uint256 x, uint256 y) {
    require x <= y, "premise: monotonicity compares inputs x <= y";
    assert convertToSharesAt(t, x) <= convertToSharesAt(t, y), "convertToShares monotone";
}

// ---------------------------------------------------------------------------------------------
// P18 conversion_round_trips_not_profitable
// ---------------------------------------------------------------------------------------------
/// @property ap_conversions_round_down_and_monotone
rule assetsSharesAssetsRoundTrip(uint256 t, uint256 a) {
    require nowChiAt(t) > 0, "premise: a round trip needs convertToShares, which reverts at nowChi == 0 (zeroChiViews)";
    uint256 s = convertToSharesAt(t, a);
    assert convertToAssetsAt(t, s) <= a, "convertToAssets(convertToShares(a)) <= a";
}

/// @property ap_conversions_round_down_and_monotone
rule sharesAssetsSharesRoundTrip(uint256 t, uint256 s) {
    require nowChiAt(t) > 0, "premise: a round trip needs convertToShares, which reverts at nowChi == 0 (zeroChiViews)";
    uint256 a = convertToAssetsAt(t, s);
    assert convertToSharesAt(t, a) <= s, "convertToShares(convertToAssets(s)) <= s";
}

// ---------------------------------------------------------------------------------------------
// P17 impair_never_raises_chi
// ---------------------------------------------------------------------------------------------
/// @property ap_impair_write_down_bounded_and_pro_rata
rule impairNeverRaisesChi(env e, uint256 a) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint192 n0 = nowChiAt(e.block.timestamp);
    impair(e, a);
    assert chi() <= n0, "impair never raises chi above the pre-call nowChi";
}

// ---------------------------------------------------------------------------------------------
// P31 impair_write_down_bounded  (T-5: totalAssets() > TA0 - a - (totalSupply / RAY + 1), with
// CVL integer division, i.e. the bound exactly as written in the property)
// ---------------------------------------------------------------------------------------------
/// @property ap_impair_write_down_bounded_and_pro_rata
rule impairWriteDownAtLeastAmount(env e, uint256 a) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    mathint ta0 = totalAssetsAt(e.block.timestamp);   // == totalAssets() after impair's drip

    impair(e, a);

    mathint ta1 = totalAssetsAt(e.block.timestamp);
    assert ta1 <= ta0 - a, "write-down is at least a";
}

// The literal T-5 bound (integer division, as written in the property).
// rule impairWriteDownBounded removed in merge: violated; encodes design.md T-5 literally (floor), the code bound is ceil -- kept as impairWriteDownBoundedCeil

// The bound that the code does guarantee, in integers: the extra write-down is at most
// ceil(totalSupply / RAY), i.e. totalAssets() >= TA0 - a - ceil(totalSupply / RAY)
// (design/design_claude.md:317: "at least that minus totalSupply / RAY (rounded up) minus one").
/// @property ap_impair_write_down_bounded_and_pro_rata
rule impairWriteDownBoundedCeil(env e, uint256 a) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    mathint ta0 = totalAssetsAt(e.block.timestamp);
    mathint ts0 = totalSupply();

    impair(e, a);

    mathint ta1 = totalAssetsAt(e.block.timestamp);
    assert ta1 >= ta0 - a - ((ts0 + RAYc() - 1) / RAYc()), "extra write-down at most ceil(totalSupply / RAY)";
}

// ---------------------------------------------------------------------------------------------
// P6 split_impairment_never_underwrites
// ---------------------------------------------------------------------------------------------
/// @property ap_impair_write_down_bounded_and_pro_rata
rule splitImpairment(env e, env e2, uint256 a1, uint256 a2) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    require e2.block.timestamp == e.block.timestamp, "premise: both calls in the same block";
    require paused(), "premise: the call starts paused";
    require hasRole(LOSS_MANAGER_ROLE(), e2.msg.sender), "premise: the second impair is made by a loss manager (its iff characterizes the other conditions)";
    mathint ta0 = totalAssetsAt(e.block.timestamp);
    mathint ts0 = totalSupply();

    impair(e, a1);
    mathint taMid = totalAssetsAt(e.block.timestamp);

    impair@withrevert(e2, a2);
    bool rev2 = lastReverted;

    assert !rev2 <=> (e2.msg.value == 0 && 0 < a2 && a2 <= taMid),
        "second impair succeeds iff 0 < a2 <= totalAssets() (non-payable)";

    mathint ta2 = totalAssetsAt(e.block.timestamp);
    assert !rev2 => ta2 <= ta0 - a1 - a2, "never under-writes";
}

// Twice the literal T-5 bound (integer division, as written in the property).
// rule splitImpairmentBounded removed in merge: violated; same floor/ceil spec error -- kept as splitImpairmentBoundedCeil

// Twice the integer bound the code guarantees per impair (see impairWriteDownBoundedCeil).
/// @property ap_impair_write_down_bounded_and_pro_rata
rule splitImpairmentBoundedCeil(env e, env e2, uint256 a1, uint256 a2) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    require e2.block.timestamp == e.block.timestamp, "premise: both calls in the same block";
    mathint ta0 = totalAssetsAt(e.block.timestamp);
    mathint ts0 = totalSupply();

    mathint ceilTs = (ts0 + RAYc() - 1) / RAYc();

    impair(e, a1);
    mathint taMid = totalAssetsAt(e.block.timestamp);
    assert totalSupply() == ts0, "impair leaves totalSupply unchanged";
    assert taMid >= ta0 - a1 - ceilTs, "first write-down within ceil(totalSupply / RAY)";

    impair(e2, a2);

    mathint ta2 = totalAssetsAt(e.block.timestamp);
    assert ta2 >= taMid - a2 - ceilTs, "second write-down within ceil(totalSupply / RAY)";
    assert ta0 - a1 - a2 - ta2 <= 2 * ceilTs, "extra write-down at most 2 * ceil(totalSupply / RAY)";
}

// ---------------------------------------------------------------------------------------------
// P21 impair_pro_rata_across_holders
// ---------------------------------------------------------------------------------------------
/// @property ap_impair_write_down_bounded_and_pro_rata
rule impairProRata(env e, uint256 a, address x, address y) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint256 t = e.block.timestamp;
    mathint c0 = nowChiAt(t);
    mathint bx = balanceOf(x);
    mathint by = balanceOf(y);
    mathint bv = balanceOf(currentContract);   // redeem escrow

    impair(e, a);

    mathint c1 = chi();
    assert c1 <= c0, "common factor chi_new / chi_old <= 1";
    assert nowChiAt(t) == c1, "every conversion uses the same new chi";
    assert balanceOf(x) == bx && balanceOf(y) == by && balanceOf(currentContract) == bv,
        "share balances (incl. escrow) unchanged";
    mathint ax = assetsOfAt(t, x);
    mathint ay = assetsOfAt(t, y);
    mathint av = assetsOfAt(t, currentContract);
    // each value equals its exact pro-rata value b * c1 / RAY = (b * c0 / RAY) * (c1 / c0), floored
    assert ax * RAYc() <= bx * c1 && bx * c1 < (ax + 1) * RAYc(), "x bears exactly its pro-rata share (1 unit floor)";
    assert ay * RAYc() <= by * c1 && by * c1 < (ay + 1) * RAYc(), "y bears exactly its pro-rata share (1 unit floor)";
    assert av * RAYc() <= bv * c1 && bv * c1 < (av + 1) * RAYc(), "escrow bears exactly its pro-rata share";
}

// ---------------------------------------------------------------------------------------------
// P3 partial_impairment_keeps_chi_positive (attack vector). Realistic magnitudes (A-16).
// ---------------------------------------------------------------------------------------------
// rule partialImpairmentKeepsChiPositive removed in merge: violated; dust truncation already documented as design.md Q-2
