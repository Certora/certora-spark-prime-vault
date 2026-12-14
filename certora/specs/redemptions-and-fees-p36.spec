// P-36 lives in its own file so that redemptions-and-fees.spec and its run of
// record stay unchanged; helpers come from that spec (its rules are not run here).
import "redemptions-and-fees.spec";

// P-36 (KNOWN-VIOLATION SPK-01), good direction, threat_model.md section 6
// note 4: same L in both runs, impair(L) succeeds in both, fee not forced to
// zero. Tolerance T-5 (design.md section 7): the write-down falls short by
// less than totalSupply/RAY + 1 assets; for an integer shortfall this equals
// ceil(totalSupply/RAY), the code's bound. The larger supply (run A's, at
// its impair) is used, so the tolerance is the more lenient of the two runs.
/// @property self_funded_exit_does_not_shift_impairment
rule self_funded_exit_does_not_shift_impairment(
    env m, env operator, env pauser, env manager, address holder,
    uint256 r, uint256 a, uint16 referral, uint256 budget, uint256 visits, uint256 loss
) {
    sameBlock(m, operator);
    sameBlock(m, pauser);
    sameBlock(m, manager);
    requireSavingsScene();
    requireStructure();
    requireClockAndSavingsModel(m);
    requireRealisticMagnitudes(m);
    address M = m.msg.sender;
    // Proven parametric invariants (invariants.spec), stated for every id:
    require forall uint256 id. (id < currentContract.processedDepositCount || id >= currentContract._depositRequests.length)
        => depositSharesById[id] == 0;   // deposit_units_only_in_pending_range (proven)
    require forall uint256 id. (id < currentContract.processedDepositCancellationCount || id >= currentContract._depositCancellationRequests.length)
        => cancellationSharesById[id] == 0;   // cancellation_units_only_in_pending_range (proven)
    require forall uint256 id. (id < currentContract.processedRedeemCount || id >= currentContract._redeemRequests.length)
        => redeemSharesById[id] == 0;   // redeem_units_only_in_pending_range (proven)
    // AssetHarness only moves balances between accounts (transfer/transferFrom)
    // and never mints after construction, so distinct accounts' balances sum to
    // at most totalSupply.
    require to_mathint(redeemAsset.balanceOf[currentContract]) + redeemAsset.balanceOf[redeemSavings]
        + redeemAsset.balanceOf[M] <= to_mathint(redeemAsset.totalSupply),
        "AssetHarness conserves the sum of balances (A-9)";
    // Run-8 counterexample artifacts (unreachable):
    require M != redeemSavings && M != redeemAsset,
        "SparkVault v1.0.1 and the asset never call requestRedeem/requestDeposit (threat_model.md section 4, two roles)";
    require currentContract.minRedeem > 0 && currentContract.minDeposit > 0,
        "_setMinRedeem/_setMinDeposit reject 0 and are the only writers (initialize calls them)";
    // requestRedeem pushes msg.sender, which must be REGISTERED; the vault never
    // is (proven reserved_accounts_stay_unregistered), so it owns no redeem entry.
    // Checked for every entry one call can visit (head..head+4, see P-24).
    uint256 head = currentContract.processedRedeemCount;
    require currentContract._redeemRequests[head].owner != currentContract
        && currentContract._redeemRequests[require_uint256(head + 1)].owner != currentContract
        && currentContract._redeemRequests[require_uint256(head + 2)].owner != currentContract
        && currentContract._redeemRequests[require_uint256(head + 3)].owner != currentContract
        && currentContract._redeemRequests[require_uint256(head + 4)].owner != currentContract,
        "No redeem entry is owned by the vault (reserved_accounts_stay_unregistered + requestRedeem's status check)";
    requireShareMirror(M);
    requireShareMirror(holder);
    require !currentContract.paused;
    // Free backing <= 0 (design.md section 4).
    require to_mathint(redeemSavings.balanceOf[currentContract])
        <= currentContract.pendingDepositSavingsShares + currentContract.pendingCancelledDepositSavingsShares;
    require currentContract.accountStatusOf[M] == ISparkPrimeVault.AccountStatus.REGISTERED;
    require holdsNoRole(M);
    require currentContract.balanceOf[M] >= r && r >= currentContract.minRedeem;
    // H is another holder that takes no action.
    require holder != M && holder != currentContract && currentContract.balanceOf[holder] > 0;
    // Operator, pauser and loss manager are distinct callers, none of them H.
    require operator.msg.sender != pauser.msg.sender && operator.msg.sender != manager.msg.sender
        && pauser.msg.sender != manager.msg.sender;
    require holder != operator.msg.sender && holder != pauser.msg.sender && holder != manager.msg.sender;
    storage initial = lastStorage;

    // Run A
    requestRedeem(m, r);
    pause(pauser);
    impair(manager, loss);
    mathint supplyA = currentContract.totalSupply;
    mathint valueA = convertToAssets(manager, currentContract.balanceOf[holder]);

    // Run B
    requestRedeem(m, r) at initial;
    requestDeposit(m, a, referral);
    processPendingRedeems(operator, budget, visits);
    pause(pauser);
    impair(manager, loss);
    mathint valueB = convertToAssets(manager, currentContract.balanceOf[holder]);

    assert (valueA - valueB) * RAY_UNIT() < supplyA + RAY_UNIT(),
        "H's value after a self-funded exit must stay within T-5 of H's value when M's shares stay escrowed";
}
