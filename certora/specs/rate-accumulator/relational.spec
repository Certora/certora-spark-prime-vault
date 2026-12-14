import "common.spec";
import "rpow_model.spec";
import "savings_model.spec";

/*
 * Two-run (relational) properties: P2, P9, P11, P20.
 * External savings vault: deterministic model of savings_model.spec (see its header for the
 * assumptions / exclusions). Without it, AUTO would return fresh nondeterministic values in each
 * run and two-run comparisons would be meaningless. The token-ghost side effects of deposit /
 * redeem are modelled, so maxWithdraw / maxRedeem (functions of the vault's savings holding)
 * shrink after redeems and react to donations.
 * Timestamp assumptions (>= rho, < 2^64) justified by rhoMonotoneNotInFuture (rate_param).
 */
methods {
    function UNPAUSER_ROLE() external returns (bytes32) envfree;
}

// Pricing / dependence observers (instrumentation, hence persistent).
persistent ghost bool gRhoWritten;
persistent ghost mathint gVsrReadsBeforeRhoWrite;
persistent ghost mathint gVsrReadsAfterRhoWrite;
persistent ghost bool gChiWrittenR;
persistent ghost mathint gFirstChiWriteR;
persistent ghost bool gChiRead;

hook Sstore currentContract.rho uint64 newRho {
    gRhoWritten = true;
}
hook Sload uint256 v currentContract.vsr {
    if (gRhoWritten) {
        gVsrReadsAfterRhoWrite = gVsrReadsAfterRhoWrite + 1;
    } else {
        gVsrReadsBeforeRhoWrite = gVsrReadsBeforeRhoWrite + 1;
    }
}
hook Sstore currentContract.chi uint192 newChi {
    if (!gChiWrittenR) {
        gChiWrittenR = true;
        gFirstChiWriteR = newChi;
    }
}
hook Sload uint192 c currentContract.chi {
    gChiRead = true;
}

definition isQueueFill(method f) returns bool =
       f.selector == sig:processPendingDeposits(uint256,uint256).selector
    || f.selector == sig:processPendingRedeems(uint256,uint256).selector
    || f.selector == sig:requestRedeem(uint256).selector;

definition isExit(method f) returns bool =
       f.selector == sig:claim(address).selector
    || f.selector == sig:transfer(address,uint256).selector
    || f.selector == sig:transferFrom(address,address,uint256).selector
    || f.selector == sig:requestDepositCancellation(uint256,uint256).selector
    || f.selector == sig:processPendingDepositCancellations(uint256,uint256).selector
    || f.selector == sig:requestRedeem(uint256).selector;

definition isQueuePricing(method f) returns bool =
       f.selector == sig:requestDeposit(uint256,uint16).selector
    || f.selector == sig:requestRedeem(uint256).selector
    || f.selector == sig:processPendingDeposits(uint256,uint256).selector
    || f.selector == sig:processPendingDepositCancellations(uint256,uint256).selector
    || f.selector == sig:processPendingRedeems(uint256,uint256).selector
    || f.selector == sig:setVSR(uint256).selector
    || f.selector == sig:impair(uint256).selector;

// A donation: `donor` sends `amt` asset tokens (shares == false) or savings shares (shares == true)
// straight to the vault, outside of any vault function.
function donate(address donor, uint256 amt, bool shares) {
    require donor != currentContract, "premise: a donation comes from an outside account (the vault never sends itself tokens outside its functions)";
    require savings() != asset(), "the savings share token is not the underlying asset";
    address tok = shares ? savings() : asset();
    bool ok = transferCVL(tok, donor, currentContract, amt);
    require ok, "the donation transfer succeeds";
}

// ---------------------------------------------------------------------------------------------
// P2 full_impairment_keeps_exits_open
// ---------------------------------------------------------------------------------------------
// (a) claim, transfer, transferFrom and requestDepositCancellation never read chi: their success
//     (and effects) are therefore identical in two states that differ only in chi.
/// @property ap_full_impairment_zeroes_value_keeps_exits_open
rule exitsNeverReadChi(method f, env e, calldataarg args)
    filtered { f -> f.selector == sig:claim(address).selector
                 || f.selector == sig:transfer(address,uint256).selector
                 || f.selector == sig:transferFrom(address,address,uint256).selector
                 || f.selector == sig:requestDepositCancellation(uint256,uint256).selector }
{
    require !gChiRead, "instrumentation: no chi read recorded before the call";
    f(e, args);
    assert !gChiRead, "exit path does not depend on chi";
}

// (b) all five exits: success from a chi > 0 state implies success from the same state after
//     a full impairment (pause if needed; impair(totalAssets()); unpause if it was unpaused),
//     which differs from the start state only in chi (and rho through the drip, see P32).
// Exit set: P-30's five exits (claim, transfer, transferFrom, requestDepositCancellation,
// processPendingDepositCancellations) plus requestRedeem (design.md section 8: accepted at chi == 0
// when not paused). processPendingRedeems is left out: it reverts at its first fill step at
// chi == 0 (convertToShares divides by nowChi), documented in design.md Q-3 and NatSpec 530-532;
// clause 5 is recorded as narrower for redeem processing. claim's payout uses the deterministic
// safeTransfer summary of common.spec, so the two runs see the same token behaviour.
/// @property ap_full_impairment_zeroes_value_keeps_exits_open
rule exitsOpenAfterFullImpairment(method f, env e, calldataarg args, env eP, env eLM, env eU)
    filtered { f -> isExit(f) }
{
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    require eP.block.timestamp == e.block.timestamp, "premise: both calls in the same block";
    require eLM.block.timestamp == e.block.timestamp, "premise: both calls in the same block";
    require eU.block.timestamp == e.block.timestamp, "premise: both calls in the same block";
    require hasRole(PAUSER_ROLE(), eP.msg.sender), "construction: a pauser performs the full write-down sequence";
    require hasRole(LOSS_MANAGER_ROLE(), eLM.msg.sender), "construction: a loss manager performs the full write-down";
    require hasRole(UNPAUSER_ROLE(), eU.msg.sender), "construction: an unpauser restores the pause flag";
    require chi() > 0, "premise: the exit is taken before a full write-down (chi > 0)";
    bool p0 = paused();
    storage s0 = lastStorage;

    f(e, args);   // succeeds from the chi > 0 state

    pause(eP) at s0;
    uint256 ta = totalAssetsAt(e.block.timestamp);
    impair(eLM, ta);
    if (!p0) {
        unpause(eU);
    }
    assert chi() == 0, "the construction reached the chi == 0 state";
    assert paused() == p0, "same pause flag as the start state";

    f@withrevert(e, args);
    assert !lastReverted, "the exit still succeeds at chi == 0";
}

// ---------------------------------------------------------------------------------------------
// P9 set_vsr_and_drip_commute_with_processing
// ---------------------------------------------------------------------------------------------
/// @property ap_queue_fills_priced_at_live_accumulator
rule setVSRCommutesWithProcessing(method f, env eOp, env eF, uint256 v, calldataarg args, address x)
    filtered { f -> f.selector == sig:requestDeposit(uint256,uint16).selector
                 || f.selector == sig:requestRedeem(uint256).selector
                 || f.selector == sig:processPendingDeposits(uint256,uint256).selector
                 || f.selector == sig:processPendingDepositCancellations(uint256,uint256).selector
                 || f.selector == sig:processPendingRedeems(uint256,uint256).selector }
{
    require eOp.block.timestamp == eF.block.timestamp, "premise: both calls in the same block";
    require eF.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require eF.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    storage s0 = lastStorage;

    setVSR(eOp, v);
    f(eF, args);
    mathint tsA = totalSupply();   mathint bA = balanceOf(x);
    mathint clA = claimableAssetsOf(x); mathint tcA = totalClaimable();
    mathint prA = pendingRedeemShares(); mathint pdA = pendingDepositSavingsShares();
    mathint srA = gSavSharesRedeemed; mathint apA = gAssetsPaid;

    f(eF, args) at s0;
    setVSR(eOp, v);
    mathint tsB = totalSupply();   mathint bB = balanceOf(x);
    mathint clB = claimableAssetsOf(x); mathint tcB = totalClaimable();
    mathint prB = pendingRedeemShares(); mathint pdB = pendingDepositSavingsShares();
    mathint srB = gSavSharesRedeemed; mathint apB = gAssetsPaid;

    assert tsA == tsB && bA == bB, "same shares minted / burned (incl. fee)";
    assert prA == prB && pdA == pdB, "same queue accounting";
    assert srA == srB && apA == apB && clA == clB && tcA == tcB, "same assets paid";
}

/// @property ap_queue_fills_priced_at_live_accumulator
rule dripCommutesWithProcessing(method f, env eD, env eF, calldataarg args, address x)
    filtered { f -> isQueueFill(f) }
{
    require eD.block.timestamp == eF.block.timestamp, "premise: both calls in the same block";
    require eF.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require eF.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    storage s0 = lastStorage;

    drip(eD);
    drip(eD);
    f(eF, args);
    mathint tsA = totalSupply();   mathint bA = balanceOf(x);
    mathint clA = claimableAssetsOf(x); mathint tcA = totalClaimable();
    mathint prA = pendingRedeemShares(); mathint pdA = pendingDepositSavingsShares();
    mathint srA = gSavSharesRedeemed; mathint apA = gAssetsPaid;

    f(eF, args) at s0;
    drip(eD);
    mathint tsB = totalSupply();   mathint bB = balanceOf(x);
    mathint clB = claimableAssetsOf(x); mathint tcB = totalClaimable();
    mathint prB = pendingRedeemShares(); mathint pdB = pendingDepositSavingsShares();
    mathint srB = gSavSharesRedeemed; mathint apB = gAssetsPaid;

    assert tsA == tsB && bA == bB, "same shares minted / burned (incl. fee)";
    assert prA == prB && pdA == pdB, "same queue accounting";
    assert srA == srB && apA == apB && clA == clB && tcA == tcB, "same assets paid";
}

// ---------------------------------------------------------------------------------------------
// P11 donations_do_not_move_prices
// ---------------------------------------------------------------------------------------------
/// @property ap_donations_cannot_manipulate_prices_or_claims
rule donationDoesNotMovePrices(env eV, uint256 s, uint256 a, address x, address donor, uint256 amt, bool shares) {
    require eV.msg.value == 0, "the function is non-payable/view: a call with ether reverts in the ABI check, so only ether-free calls are meaningful";
    uint192 n0  = nowChi(eV);
    uint256 ca0 = convertToAssets(eV, s);
    uint256 cs0 = convertToShares@withrevert(eV, a); bool rs0 = lastReverted;
    uint256 cl0 = claimableAssetsOf(x);
    uint256 tc0 = totalClaimable();
    uint256 al0 = availableLiquidAssets(eV);

    donate(donor, amt, shares);

    assert nowChi(eV) == n0, "nowChi unchanged";
    assert convertToAssets(eV, s) == ca0, "convertToAssets unchanged (redeem payout per share)";
    uint256 cs1 = convertToShares@withrevert(eV, a); bool rs1 = lastReverted;
    assert rs0 == rs1 && (!rs0 => cs0 == cs1), "convertToShares unchanged";
    assert claimableAssetsOf(x) == cl0 && totalClaimable() == tc0, "donation is nobody's claim";
    uint256 al1 = availableLiquidAssets(eV);
    assert al1 >= al0, "donation can only raise availableLiquidAssets";
}

// Deposit fills: identical with or without a prior donation.
/// @property ap_donations_cannot_manipulate_prices_or_claims
rule donationDoesNotChangeDepositFills(env e, uint256 m, uint256 n, address x, address donor, uint256 amt, bool shares) {
    storage s0 = lastStorage;
    processPendingDeposits(e, m, n);
    mathint tsA = totalSupply(); mathint bA = balanceOf(x);
    mathint pdA = pendingDepositSavingsShares(); mathint hdA = processedDepositCount();

    uint256 dummy = totalSupply() at s0;   // restore the start state
    donate(donor, amt, shares);
    processPendingDeposits(e, m, n);
    mathint tsB = totalSupply(); mathint bB = balanceOf(x);
    mathint pdB = pendingDepositSavingsShares(); mathint hdB = processedDepositCount();

    assert tsA == tsB && bA == bB, "deposit fills mint the same shares";
    assert pdA == pdB && hdA == hdB, "same deposit queue progress";
}

// Redeem fills and cancellation payouts: an asset donation changes nothing; a savings-share
// donation can raise liquidity (fill volume) but, per filled volume, the payout and the claims
// are identical -- the donated value is never credited to anyone.
/// @property ap_donations_cannot_manipulate_prices_or_claims
rule donationDoesNotChangePayouts(method f, env e, calldataarg args, address x, address donor, uint256 amt, bool shares)
    filtered { f -> f.selector == sig:processPendingRedeems(uint256,uint256).selector
                 || f.selector == sig:processPendingDepositCancellations(uint256,uint256).selector }
{
    storage s0 = lastStorage;
    f(e, args);
    mathint tsA = totalSupply(); mathint prA = pendingRedeemShares();
    mathint pcA = pendingCancelledDepositSavingsShares();
    mathint hrA = processedRedeemCount(); mathint hcA = processedDepositCancellationCount();
    mathint clA = claimableAssetsOf(x); mathint tcA = totalClaimable();
    mathint srA = gSavSharesRedeemed; mathint apA = gAssetsPaid;

    uint256 dummy = totalSupply() at s0;   // restore the start state
    donate(donor, amt, shares);
    f(e, args);
    mathint tsB = totalSupply(); mathint prB = pendingRedeemShares();
    mathint pcB = pendingCancelledDepositSavingsShares();
    mathint hrB = processedRedeemCount(); mathint hcB = processedDepositCancellationCount();
    mathint clB = claimableAssetsOf(x); mathint tcB = totalClaimable();
    mathint srB = gSavSharesRedeemed; mathint apB = gAssetsPaid;

    bool sameVolume = tsA == tsB && prA == prB && pcA == pcB && hrA == hrB && hcA == hcB;
    assert !shares => sameVolume, "an asset donation does not change the fill volume";
    assert sameVolume => (srA == srB && apA == apB && clA == clB && tcA == tcB),
        "per filled volume, payouts and claims are unchanged by a donation";
}

// ---------------------------------------------------------------------------------------------
// P20 queue_pricing_uses_freshly_dripped_chi
// ---------------------------------------------------------------------------------------------
/// @property ap_queue_fills_priced_at_live_accumulator
rule queuePricingUsesFreshChi(method f, env e, calldataarg args)
    filtered { f -> isQueuePricing(f) }
{
    require e.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require e.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    uint64  r0 = rho();
    uint192 n0 = nowChiAt(e.block.timestamp);
    require !gRhoWritten && !gChiWrittenR, "instrumentation: no rho/chi write recorded before the call";
    require gVsrReadsBeforeRhoWrite == 0 && gVsrReadsAfterRhoWrite == 0, "instrumentation: vsr read counters start at 0";

    f(e, args);

    assert rho() == e.block.timestamp, "rho == block.timestamp";
    assert e.block.timestamp > r0 => (gChiWrittenR && gFirstChiWriteR == n0),
        "the chi in force is the block's nowChi (for impair: before its write-down)";
    assert f.selector != sig:impair(uint256).selector => chi() == n0, "chi == nowChi of the block";
    // Every nowChi() evaluation after the drip found rho == block.timestamp (no vsr read), and the
    // only vsr read before the drip's rho write is the drip itself: every conversion in the call
    // (incl. processPendingDeposits' capacity conversion) is priced at the stored, fresh chi.
    assert gVsrReadsAfterRhoWrite == 0, "no conversion priced from a stale accumulator";
    assert gVsrReadsBeforeRhoWrite <= 1, "no conversion priced before the drip";
}

/// @property ap_queue_fills_priced_at_live_accumulator
rule earlierDripDoesNotChangeFill(method f, env eD, env eF, calldataarg args, address x)
    filtered { f -> f.selector == sig:requestDeposit(uint256,uint16).selector
                 || f.selector == sig:requestRedeem(uint256).selector
                 || f.selector == sig:processPendingDeposits(uint256,uint256).selector
                 || f.selector == sig:processPendingDepositCancellations(uint256,uint256).selector
                 || f.selector == sig:processPendingRedeems(uint256,uint256).selector }
{
    require eD.block.timestamp == eF.block.timestamp, "premise: both calls in the same block";
    require eF.block.timestamp >= rho(), "rho is never in the future: rhoMonotoneNotInFuture (rate_param.spec) proves the step, initialize sets rho = block.timestamp";
    require eF.block.timestamp < 2^64, "block timestamps fit in uint64: rho is stored as uint64 and 2^64 s is about 5.8e11 years";
    storage s0 = lastStorage;

    f(eF, args);
    mathint tsA = totalSupply(); mathint bA = balanceOf(x);
    mathint clA = claimableAssetsOf(x); mathint srA = gSavSharesRedeemed; mathint apA = gAssetsPaid;

    drip(eD) at s0;
    f(eF, args);
    mathint tsB = totalSupply(); mathint bB = balanceOf(x);
    mathint clB = claimableAssetsOf(x); mathint srB = gSavSharesRedeemed; mathint apB = gAssetsPaid;

    assert tsA == tsB && bA == bB, "an earlier same-block drip does not change shares minted / burned";
    assert clA == clB && srA == srB && apA == apB, "an earlier same-block drip does not change payouts";
}
