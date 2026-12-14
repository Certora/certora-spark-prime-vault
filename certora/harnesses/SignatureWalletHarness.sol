// SPDX-License-Identifier: AGPL-3.0-or-later
pragma solidity 0.8.34;

/// A read-only ERC-1271 response for one symbolic call. The Prover chooses the
/// outcome, length and leading word independently in the arbitrary start state.
/// Bytes beyond the leading word have no effect on a bytes4 ABI decode.
contract SignatureWalletHarness {
    bool public rejects;
    uint256 public responseLength;
    bytes32 public firstWord;

    function codeLength(address signer) external view returns (uint256) {
        return signer.code.length;
    }

    function responseAuthorizes() external view returns (bool) {
        return !rejects && responseLength >= 32 && firstWord == bytes32(bytes4(0x1626ba7e));
    }

    function isValidSignature(bytes32, bytes calldata) external view returns (bytes4) {
        if (rejects) revert();
        bytes32 word = firstWord;
        uint256 length = responseLength;
        assembly {
            let buffer := mload(0x40)
            mstore(buffer, word)
            return(buffer, length)
        }
    }
}
