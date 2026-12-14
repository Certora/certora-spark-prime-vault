/*
 * Deterministic model of the external savings vault (ERC-4626, `savings`) and of
 * SafeERC20.forceApprove (used in initialize).
 *
 * Why: the savings vault is not in the scene. The default AUTO model gives a fresh result on every
 * call and HAVOC_ECF for deposit / redeem, which (a) havocs the ghost mirrors / instrumentation and
 * the ERC20 ghost balances, and (b) makes two-run comparisons meaningless.
 *
 * Model (ASSUMPTIONS, A-12: the savings price is constant inside the block):
 *   - convertToShares / convertToAssets / asset : uninterpreted deterministic functions;
 *   - maxRedeem(o) / maxWithdraw(o) : deterministic functions of the owner's savings-share holding
 *     (balanceByToken[savings][o]), non-decreasing in that holding;
 *   - deposit(a, r): pulls `a` asset tokens from the caller (reverts if it does not hold them) and
 *     credits a deterministic number of savings shares to r;
 *   - redeem(s, r, o): reverts deterministically (savRedeemReverts, models owner-specific failures
 *     that the vault's try/catch handles) or if o holds fewer than s shares; otherwise burns s shares
 *     of o and credits a deterministic asset amount to r.
 * Excluded: savings price moves inside a transaction, fees/rebasing of the savings vault, allowance
 * checks on redeem by a non-owner, reentrancy from the savings vault into SparkPrimeVault.
 * Reach: wildcard entries with the default UNRESOLVED policy -> exactly the calls the vault makes on
 * `savings` (the vault's own public convertTo* are only called internally, never through an
 * unresolved external call).
 */
methods {
    function _.convertToShares(uint256 a) external => savToShares(calledContract, a) expect uint256;
    function _.convertToAssets(uint256 s) external => savToAssets(calledContract, s) expect uint256;
    function _.maxRedeem(address o) external
        => savMaxRedeem(calledContract, o, balanceByToken[calledContract][o]) expect uint256;
    function _.maxWithdraw(address o) external
        => savMaxWithdraw(calledContract, o, balanceByToken[calledContract][o]) expect uint256;
    function _.deposit(uint256 a, address r) external
        => cvlSavDeposit(calledContract, executingContract, a, r) expect uint256;
    function _.redeem(uint256 s, address r, address o) external
        => cvlSavRedeem(calledContract, s, r, o) expect uint256;
    function _.asset() external => savAsset(calledContract) expect address;

    // forceApprove performs a low-level call that the Prover cannot resolve; model it as the
    // ERC20 approve of the protocol token model (custom_summaries.spec).
    function SafeERC20.forceApprove(address token, address spender, uint256 value) internal
        => cvlForceApprove(executingContract, token, spender, value);
}

ghost savToShares(address, uint256) returns uint256;
ghost savToAssets(address, uint256) returns uint256;
ghost savMaxRedeem(address, address, uint256) returns uint256 {
    axiom forall address v. forall address o. forall uint256 h1. forall uint256 h2.
        h1 <= h2 => savMaxRedeem(v, o, h1) <= savMaxRedeem(v, o, h2);
}
ghost savMaxWithdraw(address, address, uint256) returns uint256 {
    axiom forall address v. forall address o. forall uint256 h1. forall uint256 h2.
        h1 <= h2 => savMaxWithdraw(v, o, h1) <= savMaxWithdraw(v, o, h2);
}
ghost savDepositShares(address, uint256) returns uint256;
ghost savRedeemValue(address, uint256) returns uint256;
ghost savRedeemReverts(address, uint256, address, address) returns bool;
ghost savAsset(address) returns address;

// Observers of what the vault pays out (non-persistent: rolled back with the reverted call).
ghost mathint gSavSharesRedeemed;
ghost mathint gAssetsPaid;

function cvlSavDeposit(address v, address caller, uint256 a, address r) returns uint256 {
    address tok = savAsset(v);
    if (balanceByToken[tok][caller] < a) {
        revert("savings deposit: insufficient assets");
    }
    uint256 out = savDepositShares(v, a);
    if (caller != v) {
        balanceByToken[tok][caller] = assert_uint256(balanceByToken[tok][caller] - a);
        balanceByToken[tok][v] = require_uint256(balanceByToken[tok][v] + a);
    }
    balanceByToken[v][r] = require_uint256(balanceByToken[v][r] + out);
    return out;
}

function cvlSavRedeem(address v, uint256 s, address r, address o) returns uint256 {
    if (savRedeemReverts(v, s, r, o) || balanceByToken[v][o] < s) {
        revert("savings redeem failed");
    }
    uint256 out = savRedeemValue(v, s);
    balanceByToken[v][o] = assert_uint256(balanceByToken[v][o] - s);
    address tok = savAsset(v);
    balanceByToken[tok][r] = require_uint256(balanceByToken[tok][r] + out);
    gSavSharesRedeemed = gSavSharesRedeemed + s;
    gAssetsPaid = gAssetsPaid + out;
    return out;
}

function cvlForceApprove(address owner, address token, address spender, uint256 value) {
    allowanceByToken[token][owner][spender] = value;
}
