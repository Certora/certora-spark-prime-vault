import "common.spec";
import "rpow_model.spec";

/*
 * Parametric / inductive properties of the rate accumulator (chi, rho, vsr).
 * Methods: every external method of SparkPrimeVault (parametric_contracts); upgradeToAndCall is
 * removed from the scene by the mandatory UUPSUpgradeable.spec import (HAVOC_ALL DELETE), which
 * matches the "except upgradeToAndCall" carve-outs in the properties.
 * Parametric calls are made @withrevert and the claims are stated for successful calls, so that
 * functions which always revert in the considered states (e.g. initialize on an initialized
 * proxy, whenNotPaused functions while paused) are checked vacuously instead of being dropped.
 * Timestamp assumptions used below: block.timestamp >= rho (proved by rule
 * rhoMonotoneNotInFuture: rho is only ever set to the current block.timestamp, and block
 * timestamps never decrease) and block.timestamp < 2^64 (rho is a uint64).
 */

// Instrumentation of chi writes (persistent: records events, survives havocs): the first chi
// write of a call (for impair: the write of its drip step, which precedes the write-down).
persistent ghost bool gChiWrittenP;
persistent ghost mathint gFirstChiWriteP;
hook Sstore currentContract.chi uint192 newV {
    if (!gChiWrittenP) {
        gChiWrittenP = true;
        gFirstChiWriteP = newV;
    }
}

// nowChi() observed at timestamp t, asserting that the observation itself does not revert.
function observeNowChi(uint256 t) returns uint192 {
    env eV;
    require eV.block.timestamp == t, "the view is evaluated at timestamp t";
    require eV.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    uint192 n = nowChi@withrevert(eV);
    assert !lastReverted, "nowChi() observation does not revert";
    return n;
}

// ---------------------------------------------------------------------------------------------
// P23 vsr_and_bounds_sane
// ---------------------------------------------------------------------------------------------
/// @property ap_initialization_yields_zero_rate
invariant vsrAndBoundsSane()
    currentContract.ext_openzeppelin_storage_Initializable._initialized == 1 =>
        (RAYc() <= minVSR() && minVSR() <= maxVSR() && maxVSR() <= MAXVSRc()
         && RAYc() <= vsr() && vsr() <= MAXVSRc());

// ---------------------------------------------------------------------------------------------
// P22 rho_monotone_and_not_in_future
// ---------------------------------------------------------------------------------------------
/// @property ap_accumulator_changes_only_by_accrual_or_impair
rule rhoMonotoneNotInFuture(method f, env e, calldataarg args) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint64 r0 = rho();

    f@withrevert(e, args);
    bool ok = !lastReverted;

    assert rho() >= r0, "rho never decreases";
    assert rho() <= e.block.timestamp, "rho is never in the future";
    assert rho() != r0 => (ok && rho() == e.block.timestamp && (isInitialize(f) || dripsInternally(f))),
        "only initialize and drip write rho, and only to block.timestamp";
}

// ---------------------------------------------------------------------------------------------
// P1 supply_frozen_between_pause_and_impair
// ---------------------------------------------------------------------------------------------
/// @property ap_supply_frozen_between_pause_and_impair
rule impairRevertsWhenNotPaused(env e, uint256 a) {
    require !paused(), "premise: not paused";
    impair@withrevert(e, a);
    assert lastReverted, "impair never succeeds while paused == false";
}

// Any single call that starts and ends in the paused state leaves totalSupply unchanged;
// chaining this step covers every interleaving between pause() and the following impair().
/// @property ap_supply_frozen_between_pause_and_impair
rule supplyFrozenWhilePaused(method f, env e, calldataarg args) {
    require paused(), "premise: the call starts paused";
    uint256 ts0 = totalSupply();

    f@withrevert(e, args);

    assert paused() => totalSupply() == ts0, "totalSupply frozen while paused";
}

// ---------------------------------------------------------------------------------------------
// P12 accrual_never_lowers_chi
// ---------------------------------------------------------------------------------------------
// Every function except impair: chi never decreases (impair's write-down is the one non-accrual
// write; its accrual step is checked separately in impairDripStepNeverLowersChi).
/// @property ap_accumulator_changes_only_by_accrual_or_impair
rule accrualNeverLowersChi(method f, env e, calldataarg args)
    filtered { f -> f.selector != sig:impair(uint256).selector }
{
    requireInitialized();
    requireInvariant vsrAndBoundsSane();
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";

    uint192 c0 = chi();
    f@withrevert(e, args);
    assert chi() >= c0, "accrual never lowers chi";
}

// The drip inside impair: its (first) chi write is the accrued value and never below the old chi.
/// @property ap_accumulator_changes_only_by_accrual_or_impair
rule impairDripStepNeverLowersChi(env e, uint256 a) {
    requireInitialized();
    requireInvariant vsrAndBoundsSane();
    require e.block.timestamp > rho(), "premise: time has elapsed since rho, so impair has an accrual step (at rho == now drip writes nothing, dripNoopWhenRhoIsNow)";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint192 c0 = chi();
    uint192 n0 = nowChiAt(e.block.timestamp);
    require !gChiWrittenP, "instrumentation: no chi write recorded before the call";

    impair(e, a);

    assert gChiWrittenP && gFirstChiWriteP == to_mathint(n0),
        "impair's drip step (its first chi write) writes the accrued value nowChi()";
    assert n0 >= c0, "the accrual step never lowers chi";
}

// The narrowing uint192 cast in drip/nowChi keeps the exact compounded value for every state in
// which the checked multiplication _rpow(vsr, dt) * chi does not overflow (in particular within
// A-16), for every vsr in [RAY, MAX_VSR] (live bounds not assumed, D-1).
/// @property ap_accumulator_changes_only_by_accrual_or_impair
rule accrualCastIsLossless(env e) {
    requireInitialized();
    requireInvariant vsrAndBoundsSane();
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";

    mathint exact = nowChiFormula(e.block.timestamp);
    uint192 c0 = chi();
    storage s0 = lastStorage;

    env eV;
    require eV.block.timestamp == e.block.timestamp, "premise: both calls in the same block";
    require eV.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    uint192 n = nowChi@withrevert(eV);
    bool nRev = lastReverted;
    assert !nRev => (exact < 2^192 && to_mathint(n) == exact), "nowChi returns the exact (uncast) value";

    drip@withrevert(e) at s0;
    bool dRev = lastReverted;
    assert !dRev => (exact < 2^192 && to_mathint(chi()) == exact && chi() >= c0),
        "drip stores the exact (uncast) value, never below chi";
}

// ---------------------------------------------------------------------------------------------
// P13 chi_changes_only_by_accrual_or_impair
// ---------------------------------------------------------------------------------------------
/// @property ap_accumulator_changes_only_by_accrual_or_impair
rule chiRhoVsrWriters(method f, env e, calldataarg args)
    filtered { f -> f.selector != sig:impair(uint256).selector }
{
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint192 c0 = chi();
    uint64  r0 = rho();
    uint256 v0 = vsr();
    uint192 n0 = nowChiAt(e.block.timestamp);

    f@withrevert(e, args);

    assert chi() != c0 =>
        (isInitialize(f) || (dripsInternally(f) && chi() == n0 && rho() == e.block.timestamp)),
        "chi changes only via the drip step (to nowChi) [or initialize]";
    assert vsr() != v0 =>
        (isInitialize(f) || f.selector == sig:setVSR(uint256).selector),
        "vsr changes only via initialize and setVSR";
    assert rho() != r0 =>
        ((isInitialize(f) || dripsInternally(f)) && rho() == e.block.timestamp),
        "rho changes only via the drip step [or initialize]";
    assert !(isInitialize(f) || dripsInternally(f)) =>
        (chi() == c0 && rho() == r0 && vsr() == v0),
        "non-accruing functions never write chi, rho or vsr";
}

/// @property ap_accumulator_changes_only_by_accrual_or_impair
rule chiImpairOnlyLowers(env e, uint256 a) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint256 v0 = vsr();
    uint192 n0 = nowChiAt(e.block.timestamp);

    impair(e, a);

    assert chi() <= n0, "impair never raises chi above the accrued value";
    assert vsr() == v0, "impair does not change vsr";
    assert rho() == e.block.timestamp, "impair's rho write is its drip";
}

// ---------------------------------------------------------------------------------------------
// P15 same_block_nowchi_moves_only_by_impair
// ---------------------------------------------------------------------------------------------
/// @property ap_accumulator_changes_only_by_accrual_or_impair
rule sameBlockNowChiOnlyImpair(method f, env e, calldataarg args)
    filtered { f -> f.selector != sig:impair(uint256).selector }
{
    requireInitialized();
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint192 n0 = nowChiAt(e.block.timestamp);

    f@withrevert(e, args);

    assert observeNowChi(e.block.timestamp) == n0, "nowChi unchanged within the block";
}

// ---------------------------------------------------------------------------------------------
// P19 holder_value_only_falls_by_impair
// ---------------------------------------------------------------------------------------------
/// @property ap_holder_value_falls_only_by_impair
rule holderValueNeverFallsWithoutImpair(method f, env e, calldataarg args, address a)
    filtered { f -> f.selector != sig:impair(uint256).selector }
{
    requireInitialized();
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint256 b0 = balanceOf(a);
    uint256 v0 = assetsOfAt(e.block.timestamp, a);

    f@withrevert(e, args);

    env eV;
    require eV.block.timestamp == e.block.timestamp, "premise: both calls in the same block";
    require eV.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    uint256 v1 = assetsOf@withrevert(eV, a);
    bool r1 = lastReverted;
    assert balanceOf(a) == b0 => (!r1 && v1 >= v0), "value of an unchanged balance never falls";
}

/// @property ap_holder_value_falls_only_by_impair
rule holderValueNeverFallsOverTime(uint256 t1, uint256 t2, address a) {
    requireInitialized();
    requireInvariant vsrAndBoundsSane();
    require rho() <= t1 && t1 <= t2, "premise: two times t1 <= t2 not before rho (rho is never in the future)";
    require t2 < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";

    uint256 v1 = assetsOfAt(t1, a);
    uint256 v2 = assetsOfAt(t2, a);
    assert v1 <= v2, "value of a fixed balance never falls with time";
}
