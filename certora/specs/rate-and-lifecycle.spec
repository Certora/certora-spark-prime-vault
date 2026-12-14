import "scene-accounting.spec";

// P-18 compares the live quote on both sides at exactly the same timestamp.
/// @property same_block_price_moves_only_by_impair
rule same_block_price_moves_only_by_impair(method f)
filtered {
    f -> f.contract == currentContract
         && f.selector != sig:impair(uint256).selector
         && f.selector != sig:upgradeToAndCall(address,bytes).selector
} {
    env e;
    calldataarg args;
    require currentContract.savings != 0;
    uint192 before = nowChi(e);
    f(e, args);
    assert nowChi(e) == before,
        "A successful ordinary vault call must preserve the live quote within the block";
}

// P-30 forks the entire scene, modifying only the packed chi field on one
// branch. Record the first outcome before executing the second branch.
/// @property full_impairment_keeps_exits_open
rule full_impairment_keeps_exits_open(method f)
filtered {
    f -> f.contract == currentContract &&
        (f.selector == sig:claim(address).selector
         || f.selector == sig:transfer(address,uint256).selector
         || f.selector == sig:transferFrom(address,address,uint256).selector
         || f.selector == sig:requestDepositCancellation(uint256,uint256).selector
         || f.selector == sig:processPendingDepositCancellations(uint256,uint256).selector)
} {
    env e;
    calldataarg args;
    require currentContract.chi > 0;
    storage initial = lastStorage;
    havoc currentContract.chi;
    require currentContract.chi == 0;
    f@withrevert(e, args);
    bool zeroPriceReverted = lastReverted;
    f@withrevert(e, args) at initial;
    assert lastReverted || !zeroPriceReverted,
        "A call admitted at a positive price must remain admitted at zero price";
}
