import "scene.spec";
import "share-supply.spec";

using SignatureWalletHarness as checkWallet;

// The actual domain is fixed in the two calls from the same storage, chain and
// contract. Its arbitrary value preserves every possible domain in this unit.
// This models the domain alone. The structured message hash and final packed
// digest in permit continue to execute in Solidity.
persistent ghost permitDomain(uint256) returns bytes32;

methods {
    function SparkPrimeVault._calculateDomainSeparator(uint256 chainId) internal returns (bytes32)
        => permitDomain(chainId);
    // EVM static calls to this modeled wallet execute its chosen raw response.
    // An unmatched selector or target retains the pessimistic default branch.
    function _.isValidSignature(bytes32,bytes) external => DISPATCHER(false);
    unresolved external in SparkPrimeVault._isValidSignature(address,bytes32,bytes) =>
        DISPATCH [SignatureWalletHarness.isValidSignature(bytes32,bytes)] default HAVOC_ECF;
    unresolved external in SparkPrimeVault.permit(address,address,uint256,uint256,bytes) =>
        DISPATCH [SignatureWalletHarness.isValidSignature(bytes32,bytes)] default HAVOC_ECF;
    unresolved external in SparkPrimeVault.permit(address,address,uint256,uint256,uint8,bytes32,bytes32) =>
        DISPATCH [SignatureWalletHarness.isValidSignature(bytes32,bytes)] default HAVOC_ECF;
}

// Observe the successful ERC-1271 STATICCALL made by the vault itself.
// This also rejects a permit path that skips the wallet callback entirely.
ghost mathint successfulWalletChecks;

hook STATICCALL(uint256 gasAmount, address target, uint256 argOffset, uint256 argLength,
    uint256 retOffset, uint256 retLength) uint256 rc {
    if (executingContract == currentContract && target == checkWallet && rc != 0 &&
        selector == sig:SignatureWalletHarness.isValidSignature(bytes32,bytes).selector) {
        successfulWalletChecks = successfulWalletChecks + 1;
    }
}

/// @property shares_leave_only_with_owner_consent
rule balance_decrease_requires_authorization(method f, env e, calldataarg args, address owner)
filtered {
    // The threat model trusts changes of implementation to the upgrade administrator.
    f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector
} {
    requireInvariant total_supply_equals_sum_of_balances();
    require owner != currentContract, "P-13 excludes redemption escrow";
    mathint balanceBefore = currentContract.balanceOf[owner];
    mathint allowanceBefore = currentContract.allowance[owner][e.msg.sender];
    f(e, args);
    mathint decrease = balanceBefore - currentContract.balanceOf[owner];
    assert decrease > 0 => e.msg.sender == owner || allowanceBefore >= decrease;
}

/// @property self_transfer_changes_nothing
rule direct_self_transfer_preserves_balance_and_supply(env e, uint256 amount) {
    uint256 balanceBefore = currentContract.balanceOf[e.msg.sender];
    uint256 supplyBefore = currentContract.totalSupply;
    transfer(e, e.msg.sender, amount);
    assert currentContract.balanceOf[e.msg.sender] == balanceBefore;
    assert currentContract.totalSupply == supplyBefore;
}

/// @property self_transfer_changes_nothing
rule delegated_self_transfer_preserves_balance_and_supply(env e, address owner, uint256 amount) {
    uint256 balanceBefore = currentContract.balanceOf[owner];
    uint256 supplyBefore = currentContract.totalSupply;
    transferFrom(e, owner, owner, amount);
    assert currentContract.balanceOf[owner] == balanceBefore;
    assert currentContract.totalSupply == supplyBefore;
}

/// @property eoa_permit_binds_signed_terms
rule signature_bytes_bind_all_terms(env e, address owner, bytes signatureBytes,
    address spenderOne, uint256 valueOne, uint256 deadlineOne,
    address spenderTwo, uint256 valueTwo, uint256 deadlineTwo) {
    require checkWallet.codeLength(e, owner) == 0, "P-34 signer is an EOA";
    require owner != 0, "A successful permit requires a nonzero owner";
    // P-34 assumes one signature recovers this same nonzero owner for at most one digest.
    // The recovery function may return a different nonzero signer for another digest.
    require (forall uint8 v. forall bytes32 r. forall bytes32 s. forall bytes32 digestOne. forall bytes32 digestTwo.
        (digestOne != digestTwo && ecrecover(digestOne,v,r,s) == owner)
            => ecrecover(digestTwo,v,r,s) != owner);
    storage start = lastStorage;
    permit(e, owner, spenderOne, valueOne, deadlineOne, signatureBytes);
    permit(e, owner, spenderTwo, valueTwo, deadlineTwo, signatureBytes) at start;
    assert spenderOne == spenderTwo && valueOne == valueTwo && deadlineOne == deadlineTwo;
}

/// @property eoa_permit_binds_signed_terms
rule signature_bytes_consume_one_nonce(env e, address owner, address spender, uint256 value,
    uint256 deadline, bytes signatureBytes) {
    mathint nonceBefore = currentContract.nonces[owner];
    permit(e, owner, spender, value, deadline, signatureBytes);
    assert currentContract.nonces[owner] == nonceBefore + 1;
}

/// @property eoa_permit_binds_signed_terms
rule signature_fields_consume_one_nonce(env e, address owner, address spender, uint256 value,
    uint256 deadline, uint8 v, bytes32 r, bytes32 s) {
    mathint nonceBefore = currentContract.nonces[owner];
    permit(e, owner, spender, value, deadline, v, r, s);
    assert currentContract.nonces[owner] == nonceBefore + 1;
}

/// @property contract_owner_permit_requires_magic_value
rule wallet_must_authorize_signature_bytes(env e, address spender, uint256 value,
    uint256 deadline, bytes signatureBytes) {
    bool authorized = checkWallet.responseAuthorizes(e);
    mathint checksBefore = successfulWalletChecks;
    permit(e, checkWallet, spender, value, deadline, signatureBytes);
    assert authorized && successfulWalletChecks > checksBefore;
}

/// @property contract_owner_permit_requires_magic_value
rule wallet_must_authorize_signature_fields(env e, address spender, uint256 value,
    uint256 deadline, uint8 v, bytes32 r, bytes32 s) {
    bool authorized = checkWallet.responseAuthorizes(e);
    mathint checksBefore = successfulWalletChecks;
    permit(e, checkWallet, spender, value, deadline, v, r, s);
    assert authorized && successfulWalletChecks > checksBefore;
}

/// @property transfer_from_requires_allowance_for_any_amount
rule delegated_transfer_requires_positive_allowance(env e, address from, address to, uint256 amount) {
    require e.msg.sender != from, "P-38 delegated caller";
    require currentContract.allowance[from][e.msg.sender] == 0, "P-38 zero allowance";
    transferFrom@withrevert(e, from, to, amount);
    assert lastReverted;
}
