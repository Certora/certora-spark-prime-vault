import "scene.spec";

using SavingsVaultHarness as supplySavings;

// The share ledger uses reversible hooks so state rollback matches Solidity.
// The mirror is shared by the structural and ERC-20 authorization checks.
ghost mapping(address => uint256) sharesByOwner {
    init_state axiom forall address owner. sharesByOwner[owner] == 0;
    init_state axiom (usum address owner. sharesByOwner[owner]) == 0;
}

hook Sload uint256 value currentContract.balanceOf[KEY address owner] {
    require value == sharesByOwner[owner];
}

hook Sstore currentContract.balanceOf[KEY address owner] uint256 value (uint256 oldValue) {
    require oldValue == sharesByOwner[owner];
    sharesByOwner[owner] = value;
}

/// @property total_supply_equals_sum_of_balances
invariant total_supply_equals_sum_of_balances()
    currentContract.totalSupply == (usum address owner. sharesByOwner[owner])
    filtered { f -> f.contract == currentContract && f.selector != sig:upgradeToAndCall(address,bytes).selector }
{
    preserved initialize(address savings, string name, string symbol, address admin, uint256 depositMin, uint256 cancelMin, uint256 redeemMin) with (env e) {
        require savings == supplySavings;
    }
}
