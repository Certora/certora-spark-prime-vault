# Structural invariants

- Five reversible ghost maps mirror native vault units. Their zero-state axioms match empty ledgers. Storage reads and previous values on stores tie each observed entry to its mirror. The sums span every address or index.
- Each pending-queue equality needs its matching range invariant to establish that completed entries and indices beyond the tail contribute zero. P-08 also requires all three range invariants and all head bounds.
- P-07 reads the linked underlying's actual balance. P-09 tests the initialized rate configuration when the savings address is nonzero. Its zero-storage constructor case gives no evidence about initialization in a deployed proxy.
- Both the constructor and all relevant preservation methods must pass for an inductive result. The implementation target, initialized proxy assumption and bounded queue scans are described in [the model review](../analysis/model-review.md).
- Initialization selects the documented savings vault. Preservation covers the current implementation until an authorized upgrade. The accounting abstraction allows arbitrary read-only signature outcomes for external signers and rejects a signature purportedly validated by the vault itself, whose code has no ERC-1271 function or fallback.
- P-02 depends on independently checked reserved-address status, escrow allowance and share-supply invariants. Its external transfer and approval checks start with an external caller distinct from the executing vault. The current implementation has no external self-call to those methods. The share-supply mirror and invariant reside in `share-supply.spec` and also support the detailed permit and transfer unit.
- Queue append checks require the relevant range invariant at the unallocated next index. To preserve each range across an append, the head-bound invariant establishes that the new entry cannot lie before the head. P-07 uses reserved-address status when checking a deposit request.

The [final results](../report/verification-results.json) record the selected cloud verdict for each rule and its independent prerequisites.
