// Imports rate_param.spec (and through it common.spec + rpow_model.spec): one spec, verified in
// parts p1 and p2, so the rate rules share one chi-write hook and one vsr/bounds invariant.
import "rate_param.spec";
use invariant vsrAndBoundsSane;
use rule rhoMonotoneNotInFuture;
use rule impairRevertsWhenNotPaused;
use rule supplyFrozenWhilePaused;
use rule accrualNeverLowersChi;
use rule impairDripStepNeverLowersChi;
use rule accrualCastIsLossless;
use rule chiRhoVsrWriters;
use rule chiImpairOnlyLowers;
use rule sameBlockNowChiOnlyImpair;
use rule holderValueNeverFallsWithoutImpair;
use rule holderValueNeverFallsOverTime;

/*
 * Function-specific properties of drip / nowChi / setVSR / setVSRBounds / impair / initialize.
 * Timestamp assumptions (block.timestamp >= rho, < 2^64) are justified by rule
 * rhoMonotoneNotInFuture (rate_param.spec).
 */

// ---------------------------------------------------------------------------------------------
// P4 drip_idempotent_within_block
// ---------------------------------------------------------------------------------------------
/// @property ap_drip_stores_projection_and_is_idempotent
rule dripNoopWhenRhoIsNow(env e) {
    require e.block.timestamp == rho(), "premise: drip in the block where rho == now";
    uint192 c0 = chi();
    storage s0 = lastStorage;

    uint192 r = drip(e);

    assert r == c0, "returns chi";
    assert lastStorage == s0, "writes nothing";
}

/// @property ap_drip_stores_projection_and_is_idempotent
rule dripTwiceInSameBlock(env e) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";

    uint192 r1 = drip(e);
    storage s1 = lastStorage;
    uint192 r2 = drip(e);

    assert r2 == r1, "second drip returns the same value";
    assert lastStorage == s1, "second drip changes no storage";
}

// ---------------------------------------------------------------------------------------------
// P5 full_impairment_semantics
// ---------------------------------------------------------------------------------------------
/// @property ap_full_impairment_zeroes_value_keeps_exits_open
rule fullImpairmentZeroesChi(env e) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint256 ta = totalAssetsAt(e.block.timestamp);
    impair(e, ta);
    assert chi() == 0, "impair(totalAssets()) sets chi to 0";
}

/// @property ap_full_impairment_zeroes_value_keeps_exits_open
rule zeroChiViews(uint256 t, uint256 s, uint256 a, address o) {
    require chi() == 0, "premise: the chi == 0 state";
    assert convertToAssetsAt(t, s) == 0, "convertToAssets is 0";
    assert totalAssetsAt(t) == 0, "totalAssets is 0";
    assert assetsOfAt(t, o) == 0, "assetsOf is 0";

    env eV;
    require eV.block.timestamp == t, "the view is evaluated at timestamp t";
    require eV.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    convertToShares@withrevert(eV, a);
    assert lastReverted, "convertToShares reverts";
}

/// @property ap_full_impairment_zeroes_value_keeps_exits_open
rule zeroChiStaysZero(env e1, env e2, uint256 v) {
    require chi() == 0, "premise: the chi == 0 state";
    storage s0 = lastStorage;

    drip(e1);
    assert chi() == 0, "drip keeps chi at 0";

    setVSR(e2, v) at s0;
    assert chi() == 0, "setVSR keeps chi at 0";
}

// ---------------------------------------------------------------------------------------------
// P7 impair_resets_accrual_base
// ---------------------------------------------------------------------------------------------
/// @property ap_impair_changes_only_chi
rule impairResetsAccrualBase(env e, env e3, uint256 a, uint256 t2) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    require e3.block.timestamp == e.block.timestamp, "premise: both calls in the same block";
    uint256 ta  = totalAssetsAt(e.block.timestamp);
    uint256 ts0 = totalSupply();

    impair(e, a);

    mathint chiNew = ((ta - a) * RAYc()) / ts0;
    assert rho() == e.block.timestamp, "rho == t";
    assert chi() == chiNew, "chi == chi_new";

    uint256 v = vsr();
    require t2 > e.block.timestamp && t2 < 2^64, "premise: a later timestamp, within uint64";
    assert to_mathint(nowChiAt(t2)) == (rpowG(v, assert_uint256(t2 - e.block.timestamp)) * chiNew) / RAYc(),
        "later accrual only over t' - t from chi_new";

    drip(e3);
    assert chi() == chiNew, "a later same-block drip keeps chi_new";
}

// ---------------------------------------------------------------------------------------------
// P8 drip_and_setvsr_commute_within_block
// ---------------------------------------------------------------------------------------------
/// @property ap_drip_stores_projection_and_is_idempotent
rule dripSetVSRCommute(env e1, env e2, uint256 v) {
    require e1.block.timestamp == e2.block.timestamp, "premise: both calls in the same block";
    require e1.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e1.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint256 t = e1.block.timestamp;
    storage s0 = lastStorage;

    drip@withrevert(e1);
    bool revA1 = lastReverted;
    setVSR@withrevert(e2, v);
    bool revA = revA1 || lastReverted;
    uint192 chiA = chi();
    uint64  rhoA = rho();
    uint256 vsrA = vsr();
    uint192 nowA = nowChiAt(t);

    setVSR@withrevert(e2, v) at s0;
    bool revB1 = lastReverted;
    drip@withrevert(e1);
    bool revB = revB1 || lastReverted;
    uint192 chiB = chi();
    uint64  rhoB = rho();
    uint256 vsrB = vsr();
    uint192 nowB = nowChiAt(t);

    assert revA == revB, "same revert outcome";
    assert !revA => (chiA == chiB && rhoA == rhoB && vsrA == vsrB && nowA == nowB),
        "same chi, rho, vsr, nowChi";
}

// ---------------------------------------------------------------------------------------------
// P10 chi_getter_reports_current_accumulator  (attack vector; expected to be violated:
// chi() is the stored accumulator, documented at ISparkPrimeVault.sol:850)
// ---------------------------------------------------------------------------------------------
// rule chiGetterEqualsNowChi removed in merge: violated; chi() is the stored accumulator by design (design.md, chi row)

// ---------------------------------------------------------------------------------------------
// P14 setvsr_requires_role_and_live_bounds
// ---------------------------------------------------------------------------------------------
/// @property ap_rate_change_gated_and_not_retroactive
rule setVSRRequiresRoleAndBounds(env e, uint256 v) {
    bool    isOp = hasRole(OPERATOR_ROLE(), e.msg.sender);
    uint256 mn   = minVSR();
    uint256 mx   = maxVSR();

    setVSR@withrevert(e, v);
    bool rev = lastReverted;

    assert !rev => (isOp && mn <= v && v <= mx), "reverts unless operator and within live bounds";
    assert !rev => vsr() == v, "on success vsr == v";
}

// ---------------------------------------------------------------------------------------------
// P16 impair_access_and_preconditions
// ---------------------------------------------------------------------------------------------
/// @property ap_impair_gated_yet_possible
rule impairAccessAndPreconditions(env e, uint256 a) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    bool    isLM = hasRole(LOSS_MANAGER_ROLE(), e.msg.sender);
    bool    p    = paused();
    uint256 ts0  = totalSupply();
    uint192 c0   = chi();

    // totalAssets() as computed after impair's drip (== nowChi-based value, see P25).
    env eV;
    require eV.block.timestamp == e.block.timestamp, "premise: both calls in the same block";
    require eV.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    uint256 ta = totalAssets@withrevert(eV);
    bool taRev = lastReverted;

    impair@withrevert(e, a);
    bool rev = lastReverted;

    assert !rev => (isLM && p && a > 0 && ts0 > 0 && !taRev && a <= ta),
        "impair reverts unless role, paused, 0 < a <= totalAssets, totalSupply > 0";
    assert !p => rev, "reverts when not paused";
    assert ts0 == 0 => rev, "reverts when totalSupply == 0";
    assert c0 == 0 => rev, "reverts when chi == 0";
}

// ---------------------------------------------------------------------------------------------
// P25 drip_stores_nowchi_and_sets_rho
// ---------------------------------------------------------------------------------------------
/// @property ap_drip_stores_projection_and_is_idempotent
rule dripStoresNowChi(env e) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint192 n0 = nowChiAt(e.block.timestamp);

    uint192 r = drip(e);

    assert chi() == n0, "stores nowChi";
    assert r == n0, "returns nowChi";
    assert rho() == e.block.timestamp, "rho == block.timestamp";
    assert nowChiAt(e.block.timestamp) == n0, "nowChi unchanged afterwards";
}

// The drip performed inside the accruing functions writes the same value.
/// @property ap_drip_stores_projection_and_is_idempotent
rule innerDripStoresNowChi(method f, env e, calldataarg args)
    filtered { f -> dripsInternally(f) && f.selector != sig:drip().selector }
{
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint64  r0 = rho();
    uint192 n0 = nowChiAt(e.block.timestamp);
    require !gChiWrittenP, "instrumentation: no chi write recorded before the call";

    f(e, args);

    assert e.block.timestamp > r0 => (gChiWrittenP && gFirstChiWriteP == n0),
        "inner drip stores the pre-call nowChi";
    assert rho() == e.block.timestamp, "inner drip sets rho";
    assert f.selector != sig:impair(uint256).selector => nowChiAt(e.block.timestamp) == n0,
        "nowChi unchanged afterwards (except impair's write-down)";
}

// ---------------------------------------------------------------------------------------------
// P26 setvsr_not_retroactive
// ---------------------------------------------------------------------------------------------
/// @property ap_rate_change_gated_and_not_retroactive
rule setVSRNotRetroactive(env e, uint256 v, uint256 t2) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint192 n0 = nowChiAt(e.block.timestamp);

    setVSR(e, v);

    assert chi() == n0, "chi == pre-call nowChi (old rate up to now)";
    assert rho() == e.block.timestamp, "rho == now";
    assert nowChiAt(e.block.timestamp) == n0, "same-block nowChi unchanged";

    require t2 > e.block.timestamp && t2 < 2^64, "premise: a later timestamp, within uint64";
    assert to_mathint(nowChiAt(t2)) == (rpowG(v, assert_uint256(t2 - e.block.timestamp)) * n0) / RAYc(),
        "later accrual at v over (t - now) only";
}

// ---------------------------------------------------------------------------------------------
// P27 setvsr_changes_only_rate_state
// ---------------------------------------------------------------------------------------------
/// @property ap_rate_change_gated_and_not_retroactive
rule setVSRChangesOnlyRateState(env e, uint256 v, address x, address y, uint256 i, address tok, bytes32 role) {
    uint256 bal0 = balanceOf(x);           uint256 ts0  = totalSupply();
    uint256 pd0  = pendingDepositSavingsShares();
    uint256 pc0  = pendingCancelledDepositSavingsShares();
    uint256 pr0  = pendingRedeemShares();
    uint256 hd0  = processedDepositCount();
    uint256 hc0  = processedDepositCancellationCount();
    uint256 hr0  = processedRedeemCount();
    uint256 cl0  = claimableAssetsOf(x);   uint256 tc0  = totalClaimable();
    uint256 mn0  = minVSR();               uint256 mx0  = maxVSR();
    bool    p0   = paused();               uint256 al0  = allowance(x, y);
    uint256 dl0  = currentContract._depositRequests.length;
    uint256 ds0  = currentContract._depositRequests[i].shares;
    uint256 cl_0 = currentContract._depositCancellationRequests.length;
    uint256 cs0  = currentContract._depositCancellationRequests[i].shares;
    uint256 rl0  = currentContract._redeemRequests.length;
    uint256 rs0  = currentContract._redeemRequests[i].shares;
    uint256 tb0  = balanceByToken[tok][x];
    bool    hr_0 = hasRole(role, x);

    uint256 fmc0 = maxCapacity();   uint256 fmd0 = minDeposit();   uint256 fmdc0 = minDepositCancellation();
    uint256 fmr0 = minRedeem();     uint256 frf0 = redeemFeeRate(); uint256 fmrf0 = maxRedeemFeeRate();
    ISparkPrimeVault.AccountStatus fas0 = currentContract.accountStatusOf[x];
    uint256 fnn0 = currentContract.nonces[x];
    address fsv0 = savings();       address fat0 = asset();
    address fdo0 = currentContract._depositRequests[i].owner;
    address fco0 = currentContract._depositCancellationRequests[i].owner;
    address fro0 = currentContract._redeemRequests[i].owner;
    uint64 fdt0 = currentContract._depositRequests[i].timestamp;
    uint64 fct0 = currentContract._depositCancellationRequests[i].timestamp;
    uint64 frt0 = currentContract._redeemRequests[i].timestamp;

    setVSR(e, v);

    assert balanceOf(x) == bal0 && totalSupply() == ts0, "balances / supply unchanged";
    assert pendingDepositSavingsShares() == pd0 && pendingCancelledDepositSavingsShares() == pc0
        && pendingRedeemShares() == pr0, "pending sums unchanged";
    assert processedDepositCount() == hd0 && processedDepositCancellationCount() == hc0
        && processedRedeemCount() == hr0, "queue heads unchanged";
    assert currentContract._depositRequests.length == dl0
        && currentContract._depositRequests[i].shares == ds0
        && currentContract._depositCancellationRequests.length == cl_0
        && currentContract._depositCancellationRequests[i].shares == cs0
        && currentContract._redeemRequests.length == rl0
        && currentContract._redeemRequests[i].shares == rs0, "queue entries unchanged";
    assert claimableAssetsOf(x) == cl0 && totalClaimable() == tc0, "claimables unchanged";
    assert minVSR() == mn0 && maxVSR() == mx0 && paused() == p0, "bounds / pause unchanged";
    assert allowance(x, y) == al0 && hasRole(role, x) == hr_0, "allowances / roles unchanged";
    assert balanceByToken[tok][x] == tb0, "no token moves";
    assert maxCapacity() == fmc0 && minDeposit() == fmd0 && minDepositCancellation() == fmdc0
        && minRedeem() == fmr0 && redeemFeeRate() == frf0 && maxRedeemFeeRate() == fmrf0,
        "configuration (capacity, minimums, fees) unchanged";
    assert currentContract.accountStatusOf[x] == fas0 && currentContract.nonces[x] == fnn0,
        "account status and permit nonce unchanged";
    assert savings() == fsv0 && asset() == fat0, "savings / asset addresses unchanged";
    assert currentContract._depositRequests[i].owner == fdo0
        && currentContract._depositCancellationRequests[i].owner == fco0
        && currentContract._redeemRequests[i].owner == fro0, "queue entry owners unchanged";
    assert currentContract._depositRequests[i].timestamp == fdt0
        && currentContract._depositCancellationRequests[i].timestamp == fct0
        && currentContract._redeemRequests[i].timestamp == frt0, "queue entry timestamps unchanged";
}

// ---------------------------------------------------------------------------------------------
// P28 setvsrbounds_does_not_touch_accumulator
// ---------------------------------------------------------------------------------------------
/// @property ap_initialization_yields_zero_rate
rule setVSRBoundsRequirements(env e, uint256 mn, uint256 mx) {
    bool isAdmin = hasRole(DEFAULT_ADMIN_ROLE(), e.msg.sender);
    setVSRBounds@withrevert(e, mn, mx);
    bool rev = lastReverted;
    assert !rev => (isAdmin && RAYc() <= mn && mn <= mx && mx <= MAXVSRc()),
        "requires DEFAULT_ADMIN_ROLE and RAY <= min <= max <= MAX_VSR";
    assert !rev => (minVSR() == mn && maxVSR() == mx), "sets the bounds";
}

/// @property ap_initialization_yields_zero_rate
rule setVSRBoundsChangesOnlyBounds(env e, uint256 mn, uint256 mx, address x, address y, uint256 i, address tok, uint256 t, bytes32 role) {
    require t >= e.block.timestamp, "premise: the projection at any time not before the call";
    uint192 c0 = chi();  uint64 r0 = rho();  uint256 v0 = vsr();
    uint192 n0 = nowChiAt(t);
    uint256 bal0 = balanceOf(x);  uint256 ts0 = totalSupply();
    uint256 pd0 = pendingDepositSavingsShares(); uint256 pr0 = pendingRedeemShares();
    uint256 pc0 = pendingCancelledDepositSavingsShares();
    uint256 cl0 = claimableAssetsOf(x); bool p0 = paused();
    uint256 ds0 = currentContract._depositRequests[i].shares;
    uint256 cs0 = currentContract._depositCancellationRequests[i].shares;
    uint256 rs0 = currentContract._redeemRequests[i].shares;
    uint256 tb0 = balanceByToken[tok][x];
    uint256 tc0 = totalClaimable();  uint256 al0 = allowance(x, y);  bool hr0 = hasRole(role, x);
    uint256 hd0 = processedDepositCount(); uint256 hc0 = processedDepositCancellationCount();
    uint256 hr_0 = processedRedeemCount();
    uint256 dl0 = currentContract._depositRequests.length;
    uint256 cl_0 = currentContract._depositCancellationRequests.length;
    uint256 rl0 = currentContract._redeemRequests.length;

    uint256 fmc0 = maxCapacity();   uint256 fmd0 = minDeposit();   uint256 fmdc0 = minDepositCancellation();
    uint256 fmr0 = minRedeem();     uint256 frf0 = redeemFeeRate(); uint256 fmrf0 = maxRedeemFeeRate();
    ISparkPrimeVault.AccountStatus fas0 = currentContract.accountStatusOf[x];
    uint256 fnn0 = currentContract.nonces[x];
    address fsv0 = savings();       address fat0 = asset();
    address fdo0 = currentContract._depositRequests[i].owner;
    address fco0 = currentContract._depositCancellationRequests[i].owner;
    address fro0 = currentContract._redeemRequests[i].owner;
    uint64 fdt0 = currentContract._depositRequests[i].timestamp;
    uint64 fct0 = currentContract._depositCancellationRequests[i].timestamp;
    uint64 frt0 = currentContract._redeemRequests[i].timestamp;

    setVSRBounds(e, mn, mx);

    assert chi() == c0 && rho() == r0 && vsr() == v0, "chi, rho, vsr unchanged";
    assert nowChiAt(t) == n0, "nowChi unchanged";
    assert balanceOf(x) == bal0 && totalSupply() == ts0 && pendingDepositSavingsShares() == pd0
        && pendingRedeemShares() == pr0 && pendingCancelledDepositSavingsShares() == pc0
        && claimableAssetsOf(x) == cl0 && paused() == p0
        && currentContract._depositRequests[i].shares == ds0 && balanceByToken[tok][x] == tb0,
        "nothing else changes";
    assert totalClaimable() == tc0 && allowance(x, y) == al0 && hasRole(role, x) == hr0,
        "claims, allowances, roles unchanged";
    assert processedDepositCount() == hd0 && processedDepositCancellationCount() == hc0
        && processedRedeemCount() == hr_0
        && currentContract._depositRequests.length == dl0
        && currentContract._depositCancellationRequests.length == cl_0
        && currentContract._redeemRequests.length == rl0
        && currentContract._depositCancellationRequests[i].shares == cs0
        && currentContract._redeemRequests[i].shares == rs0, "queues unchanged";
    assert maxCapacity() == fmc0 && minDeposit() == fmd0 && minDepositCancellation() == fmdc0
        && minRedeem() == fmr0 && redeemFeeRate() == frf0 && maxRedeemFeeRate() == fmrf0,
        "configuration (capacity, minimums, fees) unchanged";
    assert currentContract.accountStatusOf[x] == fas0 && currentContract.nonces[x] == fnn0,
        "account status and permit nonce unchanged";
    assert savings() == fsv0 && asset() == fat0, "savings / asset addresses unchanged";
    assert currentContract._depositRequests[i].owner == fdo0
        && currentContract._depositCancellationRequests[i].owner == fco0
        && currentContract._redeemRequests[i].owner == fro0, "queue entry owners unchanged";
    assert currentContract._depositRequests[i].timestamp == fdt0
        && currentContract._depositCancellationRequests[i].timestamp == fct0
        && currentContract._redeemRequests[i].timestamp == frt0, "queue entry timestamps unchanged";
}

// ---------------------------------------------------------------------------------------------
// P30 accrual_monotone_in_time_and_rate
// ---------------------------------------------------------------------------------------------
// The monotonicity of the routine itself is axiom A5 / A6 of the rpow summary (rpow_model.spec;
// an assumption about the real square-and-multiply loop, not re-checked on real code here).
// These rules prove that nowChi() inherits the monotonicity through the contract's own
// `_rpow(vsr, dt) * chi / RAY` and uint192 narrowing.
/// @property ap_accrual_compounds_with_time_and_rate
rule nowChiMonotoneInTime(uint256 t1, uint256 t2) {
    requireInitialized();
    requireInvariant vsrAndBoundsSane();
    require rho() <= t1 && t1 <= t2 && t2 < 2^64, "premise: two times t1 <= t2 not before rho (rho is never in the future), within uint64";
    assert nowChiAt(t1) <= nowChiAt(t2), "later timestamp never gives a smaller nowChi";
}

// Same stored (chi, rho), same elapsed time, larger vsr: setVSR at block rho changes only vsr.
/// @property ap_accrual_compounds_with_time_and_rate
rule nowChiMonotoneInRate(env e, uint256 v, uint256 t) {
    requireInitialized();
    requireInvariant vsrAndBoundsSane();
    require e.block.timestamp == rho(), "construction: setVSR in block rho changes only vsr (its drip is a no-op), giving two states that differ only in vsr";
    require t > e.block.timestamp && t < 2^64, "premise: a later timestamp, within uint64";
    uint192 c0 = chi();
    uint256 v0 = vsr();
    require v0 <= v, "premise: a larger (or equal) rate";
    uint192 nOld = nowChiAt(t);

    setVSR(e, v);

    assert chi() == c0 && to_mathint(rho()) == to_mathint(e.block.timestamp), "same stored (chi, rho)";
    assert nowChiAt(t) >= nOld, "a larger vsr never gives a smaller nowChi";
}

// ---------------------------------------------------------------------------------------------
// P32 impair_changes_only_chi
// ---------------------------------------------------------------------------------------------
/// @property ap_impair_changes_only_chi
rule impairChangesOnlyChi(env e, uint256 a, address x, address y, uint256 i, address tok, bytes32 role) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint256 bal0 = balanceOf(x);           uint256 ts0  = totalSupply();
    uint256 pd0  = pendingDepositSavingsShares();
    uint256 pc0  = pendingCancelledDepositSavingsShares();
    uint256 pr0  = pendingRedeemShares();
    uint256 hd0  = processedDepositCount();
    uint256 hc0  = processedDepositCancellationCount();
    uint256 hr0  = processedRedeemCount();
    uint256 cl0  = claimableAssetsOf(x);   uint256 tc0  = totalClaimable();
    uint256 v0   = vsr();
    uint256 mn0  = minVSR();               uint256 mx0  = maxVSR();
    bool    p0   = paused();               uint256 al0  = allowance(x, y);
    uint256 dl0  = currentContract._depositRequests.length;
    uint256 ds0  = currentContract._depositRequests[i].shares;
    uint256 cl_0 = currentContract._depositCancellationRequests.length;
    uint256 cs0  = currentContract._depositCancellationRequests[i].shares;
    uint256 rl0  = currentContract._redeemRequests.length;
    uint256 rs0  = currentContract._redeemRequests[i].shares;
    uint256 tb0  = balanceByToken[tok][x];
    bool    hr_0 = hasRole(role, x);

    uint256 fmc0 = maxCapacity();   uint256 fmd0 = minDeposit();   uint256 fmdc0 = minDepositCancellation();
    uint256 fmr0 = minRedeem();     uint256 frf0 = redeemFeeRate(); uint256 fmrf0 = maxRedeemFeeRate();
    ISparkPrimeVault.AccountStatus fas0 = currentContract.accountStatusOf[x];
    uint256 fnn0 = currentContract.nonces[x];
    address fsv0 = savings();       address fat0 = asset();
    address fdo0 = currentContract._depositRequests[i].owner;
    address fco0 = currentContract._depositCancellationRequests[i].owner;
    address fro0 = currentContract._redeemRequests[i].owner;
    uint64 fdt0 = currentContract._depositRequests[i].timestamp;
    uint64 fct0 = currentContract._depositCancellationRequests[i].timestamp;
    uint64 frt0 = currentContract._redeemRequests[i].timestamp;

    impair(e, a);

    assert rho() == e.block.timestamp, "rho only through drip";
    assert balanceOf(x) == bal0 && totalSupply() == ts0, "balances / supply unchanged";
    assert pendingDepositSavingsShares() == pd0 && pendingCancelledDepositSavingsShares() == pc0
        && pendingRedeemShares() == pr0, "pending sums unchanged";
    assert processedDepositCount() == hd0 && processedDepositCancellationCount() == hc0
        && processedRedeemCount() == hr0, "queue heads unchanged";
    assert currentContract._depositRequests.length == dl0
        && currentContract._depositRequests[i].shares == ds0
        && currentContract._depositCancellationRequests.length == cl_0
        && currentContract._depositCancellationRequests[i].shares == cs0
        && currentContract._redeemRequests.length == rl0
        && currentContract._redeemRequests[i].shares == rs0, "queues unchanged";
    assert claimableAssetsOf(x) == cl0 && totalClaimable() == tc0, "claimables unchanged";
    assert vsr() == v0 && minVSR() == mn0 && maxVSR() == mx0 && paused() == p0, "rate config / pause unchanged";
    assert allowance(x, y) == al0 && hasRole(role, x) == hr_0, "allowances / roles unchanged";
    assert balanceByToken[tok][x] == tb0, "no asset or savings share moves";
    assert maxCapacity() == fmc0 && minDeposit() == fmd0 && minDepositCancellation() == fmdc0
        && minRedeem() == fmr0 && redeemFeeRate() == frf0 && maxRedeemFeeRate() == fmrf0,
        "configuration (capacity, minimums, fees) unchanged";
    assert currentContract.accountStatusOf[x] == fas0 && currentContract.nonces[x] == fnn0,
        "account status and permit nonce unchanged";
    assert savings() == fsv0 && asset() == fat0, "savings / asset addresses unchanged";
    assert currentContract._depositRequests[i].owner == fdo0
        && currentContract._depositCancellationRequests[i].owner == fco0
        && currentContract._redeemRequests[i].owner == fro0, "queue entry owners unchanged";
    assert currentContract._depositRequests[i].timestamp == fdt0
        && currentContract._depositCancellationRequests[i].timestamp == fct0
        && currentContract._redeemRequests[i].timestamp == frt0, "queue entry timestamps unchanged";
}

// ---------------------------------------------------------------------------------------------
// P36 drip_and_nowchi_liveness
// ---------------------------------------------------------------------------------------------
// Conditions, as listed by the property: vsr <= MAX_VSR (with vsr >= RAY from the proved
// invariant); chi <= 2^128; "the elapsed time since rho keeps the compounded factor within A-16":
// read as (i) the accrued accumulator stays within A-16 (nowChi() <= 2^128, design.md:68) and
// (ii) the compounded factor itself stays within the A-16 magnitude, i.e. the factor applied to a
// unit accumulator (chi == RAY) stays <= 2^128 (rpow(vsr, dt) <= 2^128). (ii) is what bounds the
// computation at chi == 0, where (i) is vacuous; it is far below the routine's overflow point
// (~2^256/RAY), where the rpow summary reverts like the real routine. Plus A-16 supply < 2^128 and
// no ether attached (non-payable functions).
// rule dripAndNowChiLiveness removed in merge: depends on A-16 magnitude requires (nowChi, supply, compounded factor <= 2^128)

// ---------------------------------------------------------------------------------------------
// P37 impair_and_setvsr_remain_possible
// ---------------------------------------------------------------------------------------------
/// @property ap_impair_gated_yet_possible
rule impairRemainsPossible(env e, uint256 a) {
    require hasRole(LOSS_MANAGER_ROLE(), e.msg.sender), "premise: caller holds LOSS_MANAGER_ROLE";
    require paused(), "premise: the call starts paused";
    require a > 0, "premise: 0 < amount";
    require totalSupply() > 0, "premise: totalSupply > 0";
    require e.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    storage s0 = lastStorage;

    drip@withrevert(e);
    require !lastReverted, "condition: drip() does not revert";
    require a <= totalAssetsAt(e.block.timestamp), "condition: a <= totalAssets() after the drip";

    impair@withrevert(e, a) at s0;
    assert !lastReverted, "impair succeeds";
}

/// @property ap_impair_gated_yet_possible
rule setVSRRemainsPossible(env e, uint256 v) {
    require hasRole(OPERATOR_ROLE(), e.msg.sender), "premise: caller holds OPERATOR_ROLE";
    require minVSR() <= v && v <= maxVSR(), "premise: v within the live bounds";
    require e.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    storage s0 = lastStorage;

    drip@withrevert(e);
    require !lastReverted, "condition: drip() does not revert";

    setVSR@withrevert(e, v) at s0;
    assert !lastReverted, "setVSR succeeds (paused or not, also at chi == 0)";
}

// ---------------------------------------------------------------------------------------------
// P38 accrual_depends_only_on_chi_vsr_elapsed
// nowChi() and the post-drip chi are the same function F(chi, vsr, block.timestamp - rho) of the
// three stored rate values only; rpowG is a deterministic function of (vsr, elapsed).
// ---------------------------------------------------------------------------------------------
/// @property ap_accrual_compounds_with_time_and_rate
rule accrualIsFunctionOfChiVsrElapsed(env e) {
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    mathint c = chi();
    mathint v = vsr();
    mathint dt = e.block.timestamp - rho();
    mathint F = dt > 0 ? ((rpowG(assert_uint256(v), assert_uint256(dt)) * c) / RAYc()) % 2^192 : c;

    assert to_mathint(nowChiAt(e.block.timestamp)) == F, "nowChi == F(chi, vsr, elapsed)";
    drip(e);
    assert to_mathint(chi()) == F, "post-drip chi == F(chi, vsr, elapsed)";
}

// ---------------------------------------------------------------------------------------------
// P40 price_views_are_side_effect_free
// ---------------------------------------------------------------------------------------------
/// @property ap_asset_views_consistent_and_side_effect_free
rule priceViewsWriteNothing(env eV, uint256 s, uint256 a, address o) {
    storage s0 = lastStorage;
    nowChi@withrevert(eV);
    assert lastStorage == s0, "nowChi writes nothing";
    convertToAssets@withrevert(eV, s);
    assert lastStorage == s0, "convertToAssets writes nothing";
    convertToShares@withrevert(eV, a);
    assert lastStorage == s0, "convertToShares writes nothing";
    totalAssets@withrevert(eV);
    assert lastStorage == s0, "totalAssets writes nothing";
    assetsOf@withrevert(eV, o);
    assert lastStorage == s0, "assetsOf writes nothing";
}

/// @property ap_asset_views_consistent_and_side_effect_free
rule priceViewsSameAfterDrip(env e, env eV, uint256 s, uint256 a, address o) {
    require eV.block.timestamp == e.block.timestamp, "premise: both calls in the same block";
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";

    uint192 n1 = nowChi@withrevert(eV);            bool rn1 = lastReverted;
    uint256 ca1 = convertToAssets@withrevert(eV, s); bool ra1 = lastReverted;
    uint256 cs1 = convertToShares@withrevert(eV, a); bool rs1 = lastReverted;
    uint256 ta1 = totalAssets@withrevert(eV);        bool rt1 = lastReverted;
    uint256 ao1 = assetsOf@withrevert(eV, o);        bool ro1 = lastReverted;

    drip(e);

    uint192 n2 = nowChi@withrevert(eV);            bool rn2 = lastReverted;
    uint256 ca2 = convertToAssets@withrevert(eV, s); bool ra2 = lastReverted;
    uint256 cs2 = convertToShares@withrevert(eV, a); bool rs2 = lastReverted;
    uint256 ta2 = totalAssets@withrevert(eV);        bool rt2 = lastReverted;
    uint256 ao2 = assetsOf@withrevert(eV, o);        bool ro2 = lastReverted;

    assert rn1 == rn2 && (!rn1 => n1 == n2), "nowChi same";
    assert ra1 == ra2 && (!ra1 => ca1 == ca2), "convertToAssets same";
    assert rs1 == rs2 && (!rs1 => cs1 == cs2), "convertToShares same";
    assert rt1 == rt2 && (!rt1 => ta1 == ta2), "totalAssets same";
    assert ro1 == ro2 && (!ro1 => ao1 == ao2), "assetsOf same";
}

// ---------------------------------------------------------------------------------------------
// P41 initialize_sets_zero_yield_rate
// ---------------------------------------------------------------------------------------------
/// @property ap_initialization_yields_zero_rate
rule initializeSetsZeroYieldRate(env e, calldataarg args, uint256 t2) {
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    initialize(e, args);

    assert chi() == RAYc() && vsr() == RAYc() && minVSR() == RAYc() && maxVSR() == RAYc(),
        "chi == vsr == minVSR == maxVSR == RAY";
    assert rho() == e.block.timestamp, "rho == block.timestamp";

    require t2 >= e.block.timestamp, "premise: the projection at any time not before the call";
    assert nowChiAt(t2) == RAYc(), "nowChi == RAY at every later time while vsr == RAY";
}
