# Independent review of the verification scene

- `scene.spec` links all five storage fields listed in `closure.json`. It bypasses AutoSetup’s generated SafeERC20 and UUPS summaries. Its three SafeERC20 adapters invoke the concrete token methods with the vault as sender and explicitly revert on token failure. The linked USDC approves every nonzero spender, so one approval models OpenZeppelin’s force-approval retry. The savings harness executes its underlying transfer and propagates receiver failures to the vault’s fallback. [Certora CVL revert semantics](https://docs.certora.com/en/latest/docs/cvl/statements.html#revert)
- The structural checks cover the current implementation between completed vault calls. Deployment, upgrades, unbounded queues and exact accrual have separate coverage limits.

## Structural invariants

Read and write hooks tie five reversible ghost ledgers to Solidity storage. The constructor axioms initialize their entries and sums to zero. P-03 through P-05 each need both the aggregate equality and the matching pending-range invariant. P-08 needs all three range invariants and the head-bound checks. Each component depends on the corresponding base and preservation verdicts. [Certora invariant semantics](https://docs.certora.com/en/latest/docs/cvl/invariants.html)

In the inspected EVMVerifier revision `db3c31251a2b7aacf69a55bd61c0338857cc343d`, `CVLCompiler.compileRule` applies scalar links before the invariant body. `CVLAstUtil` then resets the main contract’s storage, applies constructor axioms and runs its constructor. The linked and zeroed fields refer to different states. The links therefore do not make all base cases vacuous. External harness storage may remain arbitrary. The implementation constructor leaves `savings` zero, so P-09’s guarded base check gives no evidence about initialized rates. [Certora base-state release notes](https://docs.certora.com/en/latest/docs/prover/changelog/prover_changelog.html)

The accounting-only scene gives `_isValidSignature` an arbitrary Boolean result for external signers and rejects the vault as signer. Its static call and ECDSA recovery cannot write storage. The vault has no ERC-1271 function or fallback. Signature-specific rules retain the original validator and wallet.

## Deployment and arithmetic

`test/TestBase.t.sol` deploys `ERC1967Proxy` with encoded `initialize` calldata. The verification target directly executes implementation bytecode. Its constructor disables initialization. UUPS requires proxy delegatecall context and a matching implementation slot. Symbolic initialized storage can support ordinary ledger properties. It cannot establish the proxy deployment sequence or successful authorized upgrades. [Certora rule initial states](https://docs.certora.com/en/latest/docs/cvl/rules.html)

The shared `_rpow` summary preserves determinism and monotonicity but abstracts exact rounding and omits its overflow revert. Exact accrual and unconditional liveness at extreme magnitudes remain open. Three optimistic loop iterations exclude longer queue scans. A timed-out, missing or sanity-failing method instance leaves that part of the queue claim open. [Certora loop-unrolling behavior](https://docs.certora.com/en/latest/docs/prover/approx/loops.html)

## Token transfer control

The cloud control exercised one permitted and one blocked zero transfer. The ordinary assertion verified; both deliberately inverted direct assertions failed, confirming that the caller can observe both outcomes. The nested Solidity catch control for a blocked transfer failed its reachability check. This adapter cannot establish behavior for a Solidity caller that catches such a revert. At this revision, the vault catches a call to the savings model’s native Solidity redeem implementation. Its underlying transfer executes directly in Solidity. [Cloud control](https://prover.certora.com/output/7508195/e1ddc41d3ecc4025aedcb07b655519ef)
