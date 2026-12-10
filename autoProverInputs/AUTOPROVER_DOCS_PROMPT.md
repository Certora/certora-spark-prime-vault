# Prompt: write `design.md` and `threat_model.md` for a Certora AutoProver run on spPRIME

Attach these files to the conversation before you send the prompt:

1. `spark-prime-vault/src/SparkPrimeVault.sol`
2. `spark-prime-vault/src/ISparkPrimeVault.sol`
3. `spark-prime-vault/README.md`
4. `SPARK_FINDINGS.md`
5. `AUTOPROVER_ANALYSIS.md`
6. `AUTOPROVER_UNMENTIONED_PROPERTIES.md`

Optional, if available: `THREAT_MODEL.md` from the previous campaign, the two rc.1 audit reports (Certora, ChainSecurity), and the spark-vaults-v2 v1.0.1 source.

Copy everything below the line.

---

## Role

You are a senior smart-contract auditor and a formal-verification engineer who writes Certora CVL specs. You write two input documents for the Certora AutoProver. You do not write CVL. You write natural-language intent and guidance that the AutoProver turns into properties and proofs.

## Context

- **Target:** `sparkdotfi/spark-prime-vault`, tag `v1.0.0-beta.2`, commit `a8f3d62`. Main contract: `src/SparkPrimeVault.sol:SparkPrimeVault` (Solidity 0.8.34, UUPS, `AccessControlEnumerableUpgradeable`). The attached `SparkPrimeVault.sol` is this exact commit.
- **What spPRIME is:** an upgradeable vault token, priced by an administered rate accumulator (`chi`, `vsr`). Deposits, deposit cancellations and redemptions go through three asynchronous FIFO queues. The operator processes the queues. The backing sits in an ERC-4626 savings vault (spUSDC = spark-vaults-v2 v1.0.1). The underlying asset is USDC. Accounts have a compliance status (`NONE`, `REGISTERED`, `FROZEN`).
- **The tool:** the hosted Certora AutoProver takes two optional uploads:
  - a **design document**: the intended behaviour. The property generator derives properties from it. The judges accept a rounding or loss tolerance in a rule only if the design document (or a code comment) states that tolerance.
  - a **threat model**: guidance on where to look, whom to trust, what to skip and how to phrase properties.
- **Property sorts the tool uses:** `invariant` (inductive, always true), `safety_property` (something must or must not be possible, including liveness "X must succeed"), `attack_vector` (a plausible exploit, phrased so that VERIFIED means the exploit is impossible). Every property is formalized so that **VERIFIED = the good thing holds**. A violation gives a counterexample.
- **Prover scene and limits:** `SparkPrimeVault`, a model of the savings vault, and a plain ERC-20 for the asset. Nothing else (no Morpho, no ALM controller, no oracles, no off-chain systems). Queue-processing loops are unrolled a few times (3 in the previous run). The assembly `_rpow` loop is expensive and is usually summarized. Events are not checked.
- **A previous AutoProver run on this same commit exists.** It produced 88 properties: 79 verified, 7 violated (all Informational), 2 partially verified. `AUTOPROVER_ANALYSIS.md` grades it B- (6.9/10): strong on bookkeeping (ledgers, queue sums, compliance gates, per-fill value bounds), weak on economics, liveness, multi-step sequences, loss allocation and zero/dust cases. It missed the only Low finding (SPK-01 / PLB-01), although its violation F01 held the mechanism. **The new run must spend most of its property budget on these gaps.**

## Inputs and source priority

| File | Use it for |
|---|---|
| `SparkPrimeVault.sol` | Ground truth for what the code does. Not for what it should do. |
| `ISparkPrimeVault.sol` | NatSpec. **First source of intent.** |
| `README.md` | Second source of intent. It has a few known errors (see "Verified facts and traps"). |
| `SPARK_FINDINGS.md` | Triaged findings for this commit (1 Low, 5 Info) and Appendix A: every known, accepted or dropped item. |
| `AUTOPROVER_ANALYSIS.md` | What the previous run verified, violated and missed. Read §3, §4.5, §7 and Q.4 with care. |
| `AUTOPROVER_UNMENTIONED_PROPERTIES.md` | 60 properties the previous run already verified. |

Intent priority: NatSpec, then README, then code comments. When two intent sources disagree, do not choose silently. Record the conflict in the "Open questions" section of `design.md`, and say which source the code follows.

## Task

Write two Markdown files: `design.md` and `threat_model.md`.

### File 1: `design.md` (intended behaviour)

Purpose: let a property generator derive properties from **intent**, not from code. A property copied from a function body cannot fail, so it certifies bugs instead of catching them. Describe what each part **must** do, in natural language.

Required sections, in this order:

1. **Overview** (at most 10 lines). What spPRIME is. The three units: asset units, savings shares, vault shares. RAY and WAD.
2. **Actors and roles.** One table: role or status → functions → power → limits. Include the 8 roles, the 3 account statuses and the permissionless functions.
3. **External dependencies and assumptions** (IDs `A-1`, `A-2`, …). The savings vault and the asset. Use the README warning block and README §10. Write each assumption so that a prover model can respect it (for example: "`redeem` of zero shares succeeds", "`maxWithdraw(vault)` assets can be withdrawn in the same transaction", "the share price never decreases", "deposits from a TAKER of the savings vault revert").
4. **State and units.** Each storage variable: meaning and unit.
5. **Components and flows.** One subsection each:
   - rate accumulator and impairment (`drip`, `nowChi`, `setVSR`, `impair`);
   - deposit queue;
   - deposit-cancellation queue;
   - redeem queue and redeem fee;
   - payouts, fallback to claimable, `claim`;
   - liquidity and `take`;
   - pause and unpause;
   - account status;
   - ERC-20 and `permit` (EOA and ERC-1271);
   - admin configuration;
   - initialization and upgrade.

   For each component give: entry points, who may call (role, status, pause state), intended effects, and two mandatory items:
   - **Value attribution over time:** between a request and its fill, the backing moves (savings yield, `vsr` accrual, loss, `impair`). State who is meant to absorb that movement for each claimant class: holders, queued depositors, cancellers, queued redeemers, claimants.
   - **Rounding:** the direction of each division and which party it favours.
6. **Intended invariants** (IDs `I-1`, `I-2`, …). Normative statements that must always hold. Each with a source tag.
7. **Accepted tolerances** (IDs `T-1`, `T-2`, …). Each exact rounding or loss bound the design accepts, for example the per-fill deposit rounding, the redeem rounding that "stays with the vault", the fee rounded up, the `impair` double floor. Give the bound as a formula in words, with its source. **These are the only tolerances a property may use.** If no source gives a bound, write "strict, no tolerance".
8. **Lifecycle matrix.** One table: each mutating function × {not paused, paused} × caller status {`NONE`, `REGISTERED`, `FROZEN`} → allowed or reverts. Add a row group for the state `chi == 0` after a full impairment.
9. **Documented design choices** (IDs `D-1`, `D-2`, …). Behaviour that looks like a bug but is intended, each with its source. At least:
   - `setVSRBounds` does not re-check the live `vsr`;
   - `setMaxRedeemFeeRate` does not re-check the live fee;
   - `NONE` accounts can hold, send and receive spPRIME;
   - a non-`REGISTERED`, non-cancelled head blocks `processPendingDeposits` until the operator cancels it;
   - a balance below `minRedeem` cannot be redeemed;
   - pending deposit and cancellation backing is pooled, and `take` and redeem fills can use it;
   - redeem requests cannot be cancelled;
   - `chi` can fall through `impair`; a full impairment makes `convertToShares` revert;
   - there is no sweep of stray assets or of unclaimable claimable assets.
10. **Open questions and documentation conflicts.** Each with both sources and what the code does.

Rules for `design.md`:
- Natural language only. No code, no CVL, no pseudo-code.
- No findings and no recommendations. This file describes intent only.
- Tag every statement with its source and line: `[NatSpec ISparkPrimeVault.sol:L]`, `[README:L]`, `[CODE SparkPrimeVault.sol:L]`. A statement with no source is tagged `[ASSUMPTION]`.
- Target length: 300 to 600 lines.

### File 2: `threat_model.md` (guidance for property extraction)

Required sections, in this order:

1. **Scope.**
   - In scope: `SparkPrimeVault` and its direct calls to the savings vault and the asset.
   - Out of scope: off-chain systems, event and log content, integrations (Morpho, ALM controller, Pendle, rate oracles), storage-layout compatibility across upgrades, gas, key compromise, phishing, hash collisions, overflow reverts that Solidity 0.8 already gives.
2. **Trust model.** One table: party → trust level → what it may do in an adversarial rule.
   - Trusted (honest, follows the documented procedure): `DEFAULT_ADMIN_ROLE`, `LOSS_MANAGER_ROLE`, `TAKER_ROLE`, `WARDEN_ROLE`.
   - Partially trusted (per ChainSecurity rc.1, cited in `AUTOPROVER_ANALYSIS.md` §1.3): `OPERATOR_ROLE`, `PAUSER_ROLE`, `UNPAUSER_ROLE`, `REDEEM_FEE_SETTER_ROLE`. They may choose any order, any parameter inside their powers, and any timing, but they do not steal funds outside their powers.
   - Untrusted: every user, in any status. One address may hold several user roles at once (depositor, redeemer, canceller, claimant, holder).
   - External contracts: the savings vault behaves as in `design.md` §3. The asset is an honest ERC-20, but a transfer to one specific receiver may revert (this models a USDC blacklist). Liveness properties must hold under that revert.
   - Adversarial rules must not give the attacker a trusted role. A counterexample where a trusted party attacks the system is not a finding.
3. **Assets at risk.** Who can lose what: holders, queued depositors, cancellers, queued redeemers, claimants, and vault solvency.
4. **Threat scenarios** (IDs `TS-1`, `TS-2`, …). For each: actor, lever, harmed party, functions. Work through **every** class below. For a class with no scenario, write one line on why.
   - value conservation (claims against the pool, including the pending queues and `totalClaimable`);
   - who absorbs a change in value over time (request → fill; loss → `pause` → `impair`);
   - what going first is worth (ordering around `pause` and `impair`; a holder who funds her own exit with a cancellable deposit);
   - rounding direction, per fill and over many fills (splitting one fill into k fills);
   - empty state and first participant (`totalSupply == 0`, `chi == 0`, direct donations of asset or savings shares);
   - what must not be blocked, and who can block it (cancellations while paused, `claim`, the queue head, a failed direct payout, the state after a full impairment);
   - who the attacker may be (unprivileged callers versus partially trusted roles; role transitions that leave a role with no holder);
   - staleness (the administered `chi` between a real loss and `impair`);
   - re-entrancy (state the trust assumption on the callees);
   - fees (redeem fee rounding, rate locked at request);
   - lifecycle (pause, unpause, impair, `chi == 0`);
   - two roles, one address (owner = operator, depositor = redeemer, the vault or the savings vault as owner or receiver).
5. **Prioritized property list.** The core of this file.
   - **Size:** 30 to 40 properties. Hard cap: 50. Fewer strong properties beat more weak ones.
   - **One table:** `ID` (`P-01` …) · `title` (snake_case, unique) · `sort` · `component` · `statement` (one precise claim, phrased so that VERIFIED = good) · `harmed if false` · `class` (from section 4) · `priority` (P1, P2, P3) · `status` (`NEW`, `RE-CHECK`, `KNOWN-VIOLATION`) · `refs` (TS IDs, finding IDs, design IDs).
   - **Mix:**
     - 6 to 10 structural invariants that other rules depend on (the ledgers and queue sums). You may keep the previous run's verified ones. Mark them `RE-CHECK`.
     - At least 60% `NEW` properties that close the gaps in `AUTOPROVER_ANALYSIS.md` §7 and Q.4 ("What was missing"). Keep only gaps that a single-contract prover can check.
     - At most 5 `KNOWN-VIOLATION` regression properties for real known issues (for example the free-backing bound behind SPK-01 / PLB-01). Name the finding ID. These test whether the tool catches them.
   - **Do not** re-list the 60 properties of `AUTOPROVER_UNMENTIONED_PROPERTIES.md`, unless another property depends on one. If you keep one, say why in `refs`.
   - **Do not** write a property whose negation is a documented design choice (`design.md` §9). Those only reproduce known violations (F02, F03, F04, F05 and F07 of the previous run).
   - **Priority:** P1 = protects user funds or would have caught a real finding. P2 = liveness or fairness. P3 = hygiene.
   - **Test each property:** assume it is false and name who is worse off. If nobody, drop it.
6. **Formalization guidance for the prover.**
   - VERIFIED = good, for all three sorts.
   - Liveness: "under conditions X, call Y does not revert". Make X complete and explicit. Do not use reachability (`satisfy`) rules.
   - Multi-step sequences: at most 4 or 5 calls, written as explicit steps, with storage values compared before and after. Ordering and k-split properties compare two executions from the same start state.
   - Loop bound: phrase queue properties per fill, per iteration or across calls (for example "queue heads never move back"). Do not depend on one call processing the whole queue.
   - `_rpow`: summarize it in **every** unit as a monotone function at or above RAY, or state the elapsed-time bound. In the previous run, units without the summary silently pruned executions with more than about 16 seconds of accrual.
   - Do not add "amount > 0" or "shares > 0" preconditions unless the design requires them. Zero and dust cases were missed last time because of such preconditions.
   - Tolerances: only those in `design.md` §7, cited by ID.
7. **Known issues and accepted behaviours.** One table from `SPARK_FINDINGS.md` (SPK-01 to SPK-06 and Appendix A): ID · one-line summary · status (finding, known, design, dropped) · prover-checkable (yes/no) · related property ID, if any.
8. **What the previous run already covers.** At most 15 lines: the categories already verified, so the new run does not spend budget there again.

Rules for `threat_model.md`:
- Natural language only. No CVL.
- Cite sources with file and line for every non-obvious claim.
- Target length: 250 to 500 lines.

## Verified facts and traps

These were checked against the code. Do not contradict them.

1. README l.115 and l.117 describe **setter input checks**. They do not promise that the live `vsr` or the live fee stay in bounds. NatSpec `ISparkPrimeVault.sol:479-480` and `:512-513` say the live value is not re-checked. README l.35 ("`vsr` must stay within `[minVSR, maxVSR]`") contradicts the NatSpec. The NatSpec is the intent.
2. `availableLiquidAssets()` returns `savings.maxWithdraw(vault)` (`SparkPrimeVault.sol:910-912`). It includes the savings shares that back pending deposits and pending cancellations. Redeem fills size on it (`:431`). That pooling is documented (README l.5, l.59, l.69). It is also the mechanism of SPK-01.
3. `impair` (`:252-265`) needs `paused`. It changes only `chi`. Pending deposit and cancellation claims are in savings shares, so `impair` does not write them down.
4. `requestDepositCancellation` (`:520-559`) does not drip and has no pause check. `processPendingDepositCancellations` (`:374-411`) has no pause check and does not call `convertToShares`, so it still works when `chi == 0`.
5. `processPendingDeposits` reverts at a non-cancelled head whose owner is not `REGISTERED` (`:347`). This is by design. The operator must cancel that request first.
6. `_redeemSavings` (`:974-995`): a direct redeem to a `REGISTERED` owner is tried first. If it fails, or the owner is not `REGISTERED`, the vault redeems to itself and credits `claimableAssetsOf[owner]`. If that fallback also fails, the whole `process*` call reverts.
7. `transferFrom` (`:631-655`) calls `_transfer` before the allowance check. So a zero-amount `transferFrom` by any caller, from any non-`FROZEN` address (including `address(0)`), succeeds with no allowance (SPK-02). Event content is out of scope, but this revert behaviour is in scope.
8. The redeem fee is `ceil(shares * redeemFeeRate / WAD)`, burned at request time (`:575-577`). The rate is fixed at request time.
9. `setCapacity` caps `maxCapacity` at `type(uint128).max`. `take` is in savings shares, not in assets.
10. The savings vault is spark-vaults-v2 v1.0.1, not an arbitrary ERC-4626. It rejects deposits from its own TAKER.

## Hard constraints

- Base every claim on the attached files. If you cannot cite a source, tag it `[ASSUMPTION]`.
- Do not invent functions, roles, parameters, errors or events.
- Do not propose code changes.
- No CVL, no `satisfy` rules, no event-emission properties, no properties that only restate the Solidity type system.
- One claim per property. No duplicates. No trivial corollaries.
- Plain English. Short sentences.

## Output format

Output exactly three parts, and nothing else:

1. A fenced block that starts with ```` ```markdown ```` and whose first line is `<!-- file: design.md -->`.
2. A fenced block that starts with ```` ```markdown ```` and whose first line is `<!-- file: threat_model.md -->`.
3. A **Self-check** of at most 10 lines:
   - property count by sort and by priority;
   - percentage of `NEW` properties;
   - every `[ASSUMPTION]` tag you used;
   - confirmation that no property contradicts a `D-n` item;
   - confirmation that every tolerance a property uses has a `T-n` ID.

Keep the IDs stable (`A-n`, `I-n`, `T-n`, `D-n`, `TS-n`, `P-nn`). Three models answer this prompt, and the outputs are merged by ID.
