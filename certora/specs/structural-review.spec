import "invariants.spec";

// Each preservation check evaluates one vault method. The stored domain
// metadata, chain identifier and executing address are fixed during a permit.
// All possible domain hashes remain available to the structural checks.
// The detailed-signature unit separately executes both public permit methods.
persistent ghost structuralPermitDomain(uint256) returns bytes32;

methods {
    function SparkPrimeVault._calculateDomainSeparator(uint256 chainId) internal returns (bytes32)
        => structuralPermitDomain(chainId);
}

// The imported accounting model accepts arbitrary read-only signature
// outcomes except for the vault itself, which has no ERC-1271 function
// or fallback. The vault's nonce and allowance writes execute in Solidity.

use invariant total_supply_equals_sum_of_balances;
use invariant vault_balance_equals_pending_redeem_shares;
use invariant pending_deposit_total_matches_queue;
use invariant deposit_units_only_in_pending_range;
use invariant pending_cancellation_total_matches_queue;
use invariant cancellation_units_only_in_pending_range;
use invariant pending_redeem_total_matches_queue;
use invariant redeem_units_only_in_pending_range;
use invariant total_claimable_equals_sum_of_claimable;
use invariant claimable_assets_are_backed;
use invariant heads_within_queue_lengths;
use invariant rate_state_is_sane;
use invariant reserved_accounts_stay_unregistered;
use invariant escrow_cannot_authorize_share_spender;
