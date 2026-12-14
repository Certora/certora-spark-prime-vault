import "scene.spec";

// ERC-1271 uses STATICCALL and ECDSA recovery is read-only. Ordinary ledger
// rules overapproximate their verdict and retain permit's caller-side require.
// This vault has code but lacks both an ERC-1271 implementation and a fallback.
methods {
    function SparkPrimeVault._isValidSignature(address signer, bytes32, bytes memory) internal returns (bool)
        => readOnlySignatureResult(signer);
}

function readOnlySignatureResult(address signer) returns bool {
    bool accepted;
    return signer != currentContract && accepted;
}
