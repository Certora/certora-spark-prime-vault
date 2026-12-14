// Use the detailed permit scene: read-only domain abstraction, actual signed
// message and digest, and pessimistic dispatch to the ERC-1271 response model.
import "share-ledger-and-permit.spec";

// The full-width successor is representable below max_uint256. At the maximum
// the word written by an unchecked uint256 increment is zero.
definition nonceWordSuccessor(uint256 before) returns mathint =
    before == max_uint256 ? 0 : to_mathint(before) + 1;

/// @property eoa_permit_binds_signed_terms
rule signature_bytes_nonce_matches_uint256_successor(env e, address owner, address spender,
    uint256 value, uint256 deadline, bytes signatureBytes) {
    uint256 nonceBefore = currentContract.nonces[owner];
    permit(e, owner, spender, value, deadline, signatureBytes);
    assert currentContract.nonces[owner] == nonceWordSuccessor(nonceBefore),
        "The bytes overload increments exactly once when representable and wraps only at max_uint256";
}

/// @property eoa_permit_binds_signed_terms
rule signature_fields_nonce_matches_uint256_successor(env e, address owner, address spender,
    uint256 value, uint256 deadline, uint8 v, bytes32 r, bytes32 s) {
    uint256 nonceBefore = currentContract.nonces[owner];
    permit(e, owner, spender, value, deadline, v, r, s);
    assert currentContract.nonces[owner] == nonceWordSuccessor(nonceBefore),
        "The v/r/s overload increments exactly once when representable and wraps only at max_uint256";
}
