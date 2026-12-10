<!-- file: threat_model.md -->
# spPRIME threat model

## 1. Scope

Verify the initialized SparkPrimeVault proxy at v1.0.0-beta.2, a8f3d62, and its direct calls to the spUSDC model and USDC model.
The target is src/SparkPrimeVault.sol, contract SparkPrimeVault, Solidity 0.8.34. [F:3–5; V:2–11,73–76]

Source keys used throughout this file:

- N = ISparkPrimeVault.sol, V = SparkPrimeVault.sol, R = spark-prime-vault/README.md.
- F = SPARK_FINDINGS.md, H = AUTOPROVER_ANALYSIS.md, U = AUTOPROVER_UNMENTIONED_PROPERTIES.md.
- B = AUTOPROVER_DOCS_PROMPT.md, AC = pinned AccessControlUpgradeable.sol. Numbers give source lines.
- A, I, T and D refer to the numbered entries in design.md. Property refs inherit the lines cited by those entries and their TS scenarios.

Test authorization at the upgrade boundary. Successor bytecode and storage-layout compatibility are outside this model.
Exclude events and logs, external collateral or portfolio systems including Morpho, the ALM controller, Pendle and oracles, and all off-chain behavior.
Exclude gas, compromised keys, phishing, hash collisions and properties that merely repeat Solidity 0.8 checked arithmetic.
A loss is a common input to the comparisons below. There is no on-chain feed announcing it. [B:99–109; H:64–72,195–199; R:36]

## 2. Trust model

| Party | Trust | Powers in a rule |
|---|---|---|
| DEFAULT_ADMIN_ROLE | Trusted | Configure valid settings, grant a replacement, authorize an ordinary upgrade. Keep successor behavior outside the scene. [R:110–125; AC:137–157] |
| LOSS_MANAGER_ROLE | Trusted | Apply the same admissible loss while paused in both histories. [N:524–535] |
| TAKER_ROLE | Trusted | Allocate savings shares as documented. External allocation can reduce locally held shares. [R:5,69] |
| WARDEN_ROLE | Trusted | Make legitimate status changes, including while a request is waiting. [R:82,87–91] |
| OPERATOR_ROLE | Partially trusted | Choose admissible rate, capacity, queue, timing, budgets and cancellations. FIFO binds within each queue. [H:72; R:73,128–129] |
| PAUSER_ROLE | Partially trusted | Choose when to pause and invoke pause again. [H:72; V:473–476] |
| UNPAUSER_ROLE | Partially trusted | Choose when to reopen the gated paths. [H:72; V:482–485] |
| REDEEM_FEE_SETTER_ROLE | Partially trusted | Choose any admissible next rate and its time. Existing net requests stay committed. [H:72; R:56–59,117] |
| User in any status | Untrusted | Choose amounts, identities, authorized calls and timing. A user can hold, request, cancel, redeem and claim in different capacities. [R:42–65,87–91; B:107] |
| spUSDC | Contract assumption | Follow A-1 through A-6 and A-8. Model the savings vault’s own TAKER check on its actual caller. [R:9–21,95–102] |
| USDC | Contract assumption | Transfer the exact amount, including zero, subject to A-7. Select one rejecting receiver for the receiver-failure variant. [R:18,25,63–65; B:108] |
| Contract signer | Untrusted, read-only | Return success, revert or arbitrary return data from the ERC-1271 static call. [V:1053–1065] |

ChainSecurity rc.1’s four partially trusted roles may exercise their stated powers in any order, with any permitted inputs.
They have no additional withdrawal authority. Never grant a trusted role to the adversarial user.
An honest configuration mistake or a missing role holder is an availability condition. An attack by a trusted role is outside the findings model. [H:72,197–199; B:104–109]

## 3. Assets at risk

- Holders own spPRIME. Their loss is the change in asset value of their continuing balance, including the effect of a smaller supply sharing a fixed write-down. [R:5,36; F:57–60]
- Pending depositors own an unfilled quantity of spUSDC. Their risks include delayed settlement, consumption without meaningful issuance, and a shortage of deliverable backing. [R:40–45,69; H:421]
- Cancellers retain spUSDC exposure through settlement. Queueing a refund does not reserve liquid savings shares. [R:5,49–52,69]
- Pending redeemers own the net escrowed share entitlement. It bears VSR and impairment until burned. Splitting fills and the request-time fee affect proceeds. [R:56–59]
- Claimants own a fixed number of USDC units. Missed credits, double settlement and permanent receiver rejection affect collection. [N:733–739; R:63–65]
- Vault solvency has two measures. Idle USDC must cover recorded credits. Total holder and queue obligations also depend on allocated capital, savings yield and losses. [R:5,36,69,75; F:376]

## 4. Threat scenarios

**TS-1 · Value conservation.** A user with overlapping claims or an operator settling one queue can make one entitlement appear twice in a valuation.
Harmed parties are all creditors. Inspect requestDeposit, both cancellation calls, requestRedeem, both other processors and claim.
Count escrow once inside totalSupply. Value both savings queues in their native units before converting. [R:5,42–59,73–75]

**TS-2 · Value over time.** A waiting user or an operator changes when a fill occurs relative to accrual, a rate change or honest impairment.
Compare holders, depositors, cancellers, net redeemers and asset claimants by their individual entitlements. Inspect drip, setVSR, impair and all three processors. [R:31–59,63]

**TS-3 · Ordering.** A holder can also own a cancellable deposit that contributes liquidity. Relative ordering of redeem settlement and loss recognition can shift the loss to a continuing holder.
Track the outsider’s loss and the free savings balance at settlement. Receipt of pooled funds alone is documented. [F:32–46,53–60; H:138,439–440; D-6]

**TS-4 · Rounding.** The operator selects fill sizes. More conversions can reduce the depositor’s shares, the redeemer’s USDC or the canceller’s refund.
Compare one settlement and k settlements of the same units at identical prices through the corresponding process calls. [H:275,449,455–457; N:625–629]

**TS-5 · Empty state.** A donor or first requester can change balances while supply is zero. Test the first owner’s actual proceeds and the identities of existing queue creditors.
Distinguish a USDC donation to spPRIME, a transfer of savings shares to spPRIME, and a zero price after impair. Inspect requestDeposit, processPendingDeposits, claim and the conversions. [R:5,36,40–45; H:420–421; F:225–227]

**TS-6 · Progress.** An operator selects a queue, entry count and quantity. A former registered owner or a receiver-specific transfer failure can delay other users.
Inspect all three processors, requestDepositCancellation and claim. Separate an authorized call succeeding, a positive fill, and ultimate collection. [N:591–630,698–707,733–739; H:273,421–422]

**TS-7 · Authority.** An ordinary caller may lack an owner’s authorization. A partially trusted operator or unpauser may leave its last role seat vacant.
Check transferFrom, permit and role changes. Assess the queued user’s route to service and the honest admin’s ability to restore it. [H:163,198,441; F:121–138,358; AC:137–180]

**TS-8 · Staleness.** After a real loss but before impair, an operator still sees an administered price. Holding times and pause do not themselves recognize the loss.
Inspect nowChi, drip, pause and impair. Measure the effect on remaining share owners locally. [R:31–36; H:195,271,278]

**TS-9 · Re-entrancy.** A callback during a payout could expose incomplete accounting to other creditors. No adversarial state-changing callback exists under A-8.
Inspect the external boundary in the processors, claim and permit. The signature call is static. No separate callback property is allocated. [H:196; F:371–372; V:978–992,1053–1062]

**TS-10 · Fees.** A fee setter chooses the rate near a request. A holder can split the request, or an operator can defer the fill.
Test requestRedeem, setRedeemFeeRate and processPendingRedeems. The owner pays a ceiling once per request. A net entry may be zero. [N:641–645,717–723; R:57; H:449]

**TS-11 · Lifecycle.** A pauser or unpauser changes which queues can progress. Honest full impairment may leave outstanding savings and asset claims alongside worthless vault shares.
Inspect pause, unpause, impair, the processors and claim. Value for a savings claimant can survive a zero administered price. [R:36,81–83; V:325–350,381–401,425–435]

**TS-12 · Identity overlap.** Compare an owner-operator, a depositor-redeemer, and spPRIME or spUSDC as potential owner or receiver.
An incorrect beneficiary or dependency-role test harms the original owner. Inspect requestDeposit, requestDepositCancellation, both payout paths and claim.
spPRIME cannot register itself. Tagged spUSDC does not originate a spPRIME deposit. It is the ordinary sleeve recipient of underlying, and spPRIME is a valid fallback receiver. Preserve feasible aliases. [H:172,197; V:291,505–510,974–992]

For a payout to spUSDC itself, token balance deltas at a sender that is also the receiver do not measure redeemed value. Check the actual owner-reachability condition and use redeem proceeds or credited assets as appropriate. [H:172; V:974–992]

## 5. Prioritized property list

P1 protects funds or detects a triaged issue. P2 protects progress or fairness. P3 covers hygiene.
Each row asks one question. NEW means the earlier spPRIME AutoProver suite missed this formulation. KNOWN-VIOLATION names an expected regression, not a verdict from this run. [B:124–134; H:134–151,435–458]

For the table, “proceeds” means the owner’s direct USDC receipt plus any increase in that owner’s credit.
“Eligible” means the call-specific conditions in §6, including a working fallback if the designated receiver rejects.
“One head” limits visits to one so that a later bad entry cannot revert an otherwise valid earlier fill. [R:63–65; N:591–630]

| ID | title | sort | component | statement | harmed if false | class | priority | status | refs |
|---|---|---|---|---|---|---|---|---|---|
| P-01 | issued_supply_reconciles | invariant | Share ledger | Total supply equals the sum of all share balances. | Holders diluted by unassigned issuance | Value conservation | P1 | RE-CHECK | TS-1, I-1, U:95; denominator for P-08 |
| P-02 | redeem_escrow_reconciles | invariant | Escrow | The vault’s spPRIME balance equals pendingRedeemShares. | Queued redeemers | Value conservation | P1 | RE-CHECK | TS-1, I-2, U:96; prevents double counting in P-11 |
| P-03 | deposit_queue_reconciles | invariant | Deposits | The deposit aggregate equals all unfilled deposit savings shares. | Pending depositors | Value conservation | P1 | RE-CHECK | TS-1, I-3, U:97; reserved units in P-08 and P-34 |
| P-04 | cancellation_queue_reconciles | invariant | Cancellations | The cancellation aggregate equals all unfilled cancellation savings shares. | Cancellers | Value conservation | P1 | RE-CHECK | TS-1, I-4, U:98; reserved units in P-08 and P-34 |
| P-05 | redeem_queue_reconciles | invariant | Redeems | The redeem aggregate equals all unfilled net redeem shares. | Queued redeemers | Value conservation | P1 | RE-CHECK | TS-1, I-5, U:99; beneficiary exposure in P-11 |
| P-06 | owner_credits_reconcile | invariant | Credits | Total claimable equals the sum of individual credits. | Asset claimants | Value conservation | P1 | RE-CHECK | TS-1, I-6, U:100; claim liabilities in P-34 |
| P-07 | idle_assets_cover_credits | invariant | Custody | USDC held at spPRIME covers totalClaimable. | Claimants sharing a short reserve | Value conservation | P1 | RE-CHECK | TS-1, I-7, H:112,120; backing for P-24 |
| P-08 | settlement_order_preserves_outside_loss_share | attack_vector | Loss allocation | At exact prices a passive holder’s impairment loss cannot exceed its loss in the matched impairment-first history merely because another holder with a cancellable deposit settled earlier. | Continuing holder | Ordering | P1 | KNOWN-VIOLATION | TS-3, TS-8, SPK-01/PLB-01, D-6, T-4 |
| P-09 | zero_source_cannot_authorize_spending | attack_vector | ERC-20 | A delegated transfer from the zero address must revert even at zero amount. | Users misidentified by transfer consumers | Authority | P1 | KNOWN-VIOLATION | TS-7, SPK-02, F:121–139; call outcome only |
| P-10 | impairment_preserves_savings_entitlement | safety_property | Loss allocation | At fixed sleeve price, a user’s combined unfilled deposit and cancellation entitlement has the same asset value immediately before and after impairment. | Depositor or canceller | Value over time | P1 | NEW | TS-2, I-3, I-4, D-8, T-5 |
| P-11 | escrow_bears_holder_loss | safety_property | Loss allocation | At zero fee, the same owner receives identical full-fill proceeds whether its equal-sized position enters redeem escrow just before impairment or just after reopening. | Redeemer or holder receiving unequal treatment | Value over time | P1 | NEW | TS-2, I-2, I-5, T-4 |
| P-12 | impairment_preserves_collectible_credit | safety_property | Claims | After a fallback credit, admissible impairment and eligible claim, the owner receives the entire pre-impair credit in USDC. | Credited owner | Value over time | P1 | NEW | TS-2, I-6, I-7, T-8 |
| P-13 | waiting_deposit_keeps_sleeve_yield | safety_property | Deposits | Full settlement after a price interval gives the depositor the T-1 mint computed from the request’s original savings shares, the fill-time savings price and the fill-time spPRIME price. | Waiting depositor | Value over time | P1 | NEW | TS-2, A-4, T-1, R:40–45 |
| P-14 | later_fee_change_cannot_reprice_escrow | attack_vector | Redeem fee | Changing the fee after a request cannot change that request’s total proceeds at matched fill prices and quantities. | Queued redeemer | Fees | P1 | NEW | TS-10, D-2, T-2, T-3 |
| P-15 | deposit_splits_bound_mint_loss | safety_property | Deposits | The k-fill mint outcome stays within the fixed-price T-6 deposit interval relative to one fill of the same savings shares. | Depositor | Rounding | P2 | NEW | TS-4, T-1, T-6 |
| P-16 | redeem_splits_bound_payout_loss | safety_property | Redeems | The k-fill proceeds stay within the fixed-price T-6 redeem interval relative to one fill of the same net vault shares. | Redeemer | Rounding | P2 | NEW | TS-4, T-2, T-6 |
| P-17 | cancellation_splits_bound_refund_loss | safety_property | Cancellations | Relative to one refund at the same price, splitting the same savings shares into k fills reduces total proceeds by zero through k minus one asset units. | Canceller | Rounding | P2 | NEW | TS-4, T-5, T-6 |
| P-18 | first_minter_cannot_capture_donation | attack_vector | First issuance | With zero starting supply, a donation of either token to spPRIME cannot increase the first owner’s minted balance for the same funded input and full settlement under identical external prices, VSR and timestamps. | Existing queue creditors or subsequent holders | Empty state | P1 | NEW | TS-5, I-3, D-9, T-1; compare issuance, H:420 |
| P-19 | funded_request_retains_a_claim | safety_property | Deposit dust | A successful deposit funded with positive USDC must leave its owner a nonzero savings-share claim at request completion. | Dust depositor whose entire payment lacks an entitlement | Empty state | P1 | KNOWN-VIOLATION | TS-5, C10/INV-01, T-5, F:392, H:421; strict whole-payment regression |
| P-20 | eligible_deposit_head_progresses | safety_property | Deposit progress | An eligible single-head call with positive admissible savings-share budget strictly reduces a live registered head’s remaining savings shares. | Waiting depositor | Progress | P2 | NEW | TS-6, D-4, N:591–601 |
| P-21 | eligible_redeem_head_progresses | safety_property | Redeem progress | An eligible single-head call with positive share budget and liquidity convertible to a vault-share unit advances the head or reduces its outstanding net shares. | Waiting redeemer | Progress | P2 | NEW | TS-6, A-5, D-8, V:425–457 |
| P-22 | paused_zero_price_refund_completes | safety_property | Cancellation progress | While paused at zero chi, an eligible full cancellation followed by a funded full head fill returns the original savings quantity’s T-5 proceeds to its owner. | Depositor after a full impairment | Lifecycle | P2 | NEW | TS-6, TS-11, D-8, T-5 |
| P-23 | blocked_recipient_does_not_block_successor | safety_property | Payout fallback | With two fully fundable payout heads and a working fallback, rejection by the first registered receiver cannot prevent the second eligible receiver from receiving its fill on the next call. | Next canceller or redeemer | Progress | P2 | NEW | TS-6, A-5–A-8, R:63–65 |
| P-24 | blocked_claim_remains_collectible | safety_property | Claims | After a rejected claim transfer, a later eligible claim pays the full original credit once the same owner can receive USDC. | Blacklisted claimant | Progress | P1 | NEW | TS-6, I-7, D-9, T-8 |
| P-25 | partial_head_keeps_precedence_across_calls | safety_property | FIFO | After a partial head fill, a later call on that queue cannot consume any units of a successor while the earlier request still has unfilled units. | Earlier queue owner | Ordering | P2 | NEW | TS-3, TS-6, I-8, H:274 |
| P-26 | restored_role_restores_service | safety_property | Role succession | After the last operator or unpauser leaves and a surviving admin grants that role to an eligible replacement, its matching eligible service call must succeed. | Queued user waiting for processing or reopening | Authority | P2 | NEW | TS-7, M-02, H:198,441, AC:137–180 |
| P-27 | ordinary_restart_cannot_revive_written_off_shares | safety_property | Zero price | Unpausing, setting an admissible VSR and accruing cannot give a fully written-off existing share position positive quoted value. | Other creditors if a written-off liability reappears | Lifecycle | P1 | NEW | TS-11, D-8, T-7 |
| P-28 | fee_only_entry_releases_successor | safety_property | Redeem dust | An entry with zero net shares after the fee cannot prevent a funded successor’s settlement across two eligible head calls. | Next redeemer | Fees | P2 | NEW | TS-6, TS-10, T-2, T-3, H:449 |
| P-29 | stale_cancel_preserves_retry | safety_property | Cancellation race | Following an intervening partial fill and rejection of the old cancellation amount, an eligible retry for the current entire remainder must succeed. | Owner racing an operator fill | Progress | P2 | NEW | TS-6, SPK-05, F:268–274, N:698–707 |
| P-30 | operator_owner_cancellation_is_value_neutral | safety_property | Cancellation alias | For the same owner and request, cancellation by the owner acting as operator yields the same owner proceeds as cancellation by a distinct operator on identical terms. | Owner whose refund could be misdirected | Identity overlap | P1 | NEW | TS-12, I-4, T-5, H:197 |
| P-31 | invalid_wallet_response_cannot_authorize | attack_vector | ERC-1271 | A nonconforming response from an owner with code cannot authorize a permit, even if the same bytes would validate by the EOA route. | Contract wallet owner | Authority | P1 | NEW | TS-7, H:163,446, V:1049–1077 |
| P-32 | savings_taker_rejection_preserves_user_funds | safety_property | Sleeve admission | An otherwise eligible requestDeposit must revert when spPRIME itself holds the savings TAKER role. | Depositor | Identity overlap | P1 | NEW | TS-12, A-2, R:97, V:504–514 |
| P-33 | eoa_signature_binds_permit_terms | attack_vector | EOA permit | From one owner nonce, one EOA signature cannot authorize distinct signed terms or domains. | Signer whose allowance could be reused | Authority | P1 | NEW | TS-7, H:163,446, V:674–692,1037–1045 |
| P-34 | settlement_preserves_funded_margin | safety_property | Solvency | At exact settlement prices a single fill cannot reduce the local backing margin defined in §6, including when fallback credits the owner. | All local creditors | Value conservation | P1 | NEW | TS-1, I-1–I-7, D-6, T-8, H:451–452 |
| P-35 | last_operator_cannot_remove_all_service | safety_property | Role availability | With requests awaiting service, the sole operator cannot leave all three queues without an authorized processor by renouncing its role. | All waiting owners until a replacement is appointed | Authority | P2 | KNOWN-VIOLATION | TS-7, M-02, H:198,441, F:358 |
| P-36 | paused_interval_prices_outstanding_shares | safety_property | Accrual | In a loss-free interval with identical start, rate and end time, a pause alone cannot change the end-time value of a fixed outstanding share position relative to the unpaused history. | Holder or queued redeemer | Staleness | P2 | NEW | TS-8, TS-11, T-7, H:278 |
| P-37 | matched_yield_preserves_local_coverage | safety_property | Solvency | In the fully locally funded carry case in §6, accrual cannot create a negative marked backing margin. | Holders exposed to an unfunded administered return | Value over time | P1 | NEW | TS-1, TS-2, T-7, F:376, H:451–452 |
| P-38 | split_requests_bound_extra_fee | safety_property | Redeem fee | At a fixed fee rate, k eligible requests for the same gross shares burn between zero and k minus one additional fee-share units compared with one request. | Redeemer | Fees | P2 | NEW | TS-10, T-3, T-6, R:56–57 |

## 6. Formalization guidance

**Direction and evidence.** Assert the good outcome for each sort. Prove structural invariants from reachable initialization and preservation before relying on them.
A KNOWN-VIOLATION is a positive control for detection. Report the first failing comparison and the affected party. A NEW row is a proposed test only.
A liveness rule must assert that the call does not revert under its stated conditions. Also assert progress where the statement promises progress.
Use rule sanity and inspect feasible zero, dust, failure and success branches. Do not use reachability witnesses. [B:124–142; H:419–423]

**Common conditions for eligible calls.** Use reachable initialized states, valid role membership, actual current status and the pause gate in design §8.
Keep timestamps nondecreasing. Explicitly bound a run to representable arithmetic, usable queue index space and a supported accrual horizon, or prove those obligations independently.
Do not assume success of the spPRIME function being tested. Test external failure at the callee. [H:163–181; V:716–730]

- A deposit request needs registration, an unpaused vault, the asset minimum, balance and allowance, admissible sleeve capacity and successful transfers to the vault and sleeve. P-32 flips the sleeve TAKER condition. [R:42,97; V:495–514]
- An owner cancellation needs a live funded deposit, registration and ownership, or a valid operator. The amount must fit the current remainder and be the entire remainder or meet the partial minimum. No drip is required. [N:698–707]
- A redeem request needs registration, an unpaused vault, sufficient balance and the gross minimum. Test a fee that consumes the entire request where the configuration admits it. [N:717–723; V:567–585]
- A deposit fill needs an operator, unpaused state and eligible visited owners. For positive progress the minimum of the call budget and convertible capacity must cover one savings-share unit. Keep zero-mint outcomes. [V:315–362]
- A cancellation fill needs an operator and a visit. For a full positive head the call budget and maxRedeem must cover its entire quantity. Allow either pause state and either payout route. [N:606–616]
- A redeem fill needs an operator, unpaused state, positive chi when the loop visits, and the specified visit and quantity budgets. Re-evaluate maxWithdraw before each fill.
  For full settlement ensure each leg’s available assets, converted down into vault shares, cover that leg. Permit burning positive shares worth zero proceeds. [N:623–632; V:425–448]
- For P-21 and P-28 a zero-net head still needs a visit, positive share budget and positive convertible liquidity. The sleeve must accept zero redemption. The successor has an eligible positive settlement. [V:425–455; R:16]
- For P-22 take one live deposit, no earlier cancellation outstanding and sufficient budget for its full refund. First request cancellation, then process its head while paused. Measure owner proceeds, including fallback. [V:374–405,520–555]
- For claim, both caller and owner must be nonfrozen, the credit positive and the vault funded. Success requires a receiver able to take USDC.
  When the owner rejects, require revert with its credit intact. For P-24 let the model clear that receiver restriction before retry. A helper cannot redirect the transfer. [N:733–739; R:63–65]
- For P-23 test each payout queue separately. Allow exactly the first receiver to reject while spPRIME and the second owner can receive. Process the two heads in two calls with sufficient budgets and liquidity at each.
  Also distinguish fallback rejection by spPRIME: when fallback is needed and the vault itself is the rejecting receiver, the whole processing call must roll back. [R:63–65; V:974–992]

**Valuation and loss.** Snapshot holdings, queue units, credits, supply and both prices at each comparison point.
Value USDC at face, spPRIME at current administered chi and spUSDC at its savings price. Value escrow within supply once. Mark queued savings units separately even when local shares are insufficient. [R:5,33,43,52,58; H:451]

For P-34 use the marked value of locally held savings shares plus idle USDC, less holder liability, the marked value of both pending savings queues and totalClaimable.
Use an unchanged pair of prices, exact conversions, no outside cash flows and one deposit, cancellation or redeem fill. Measure the signed margin before and after each fill. It can start negative. [R:5,18,42–65; H:451]

For P-37 value fractional units at the specified prices before flooring. Start with idle USDC equal to credits, enough savings shares for both savings queues and nonnegative local margin.
Hold quantities and external allocations fixed. The sleeve’s proportional price increase over the interval must cover the administered accrual factor under T-7.
Advance time, call drip, and revalue the entire ledger. This conditional test makes no claim about assets deployed elsewhere. [R:5,31–36,69; F:376; H:451–452]

For P-08 compare histories from the same pre-recognition snapshot, including the same loss, queue ownership, amounts, external cash flows and rates.
Use a holder distinct from all transacting users, whose balance stays fixed. Include a redeem owner who also has a cancellable deposit.
Require the redeem owner’s pending deposit to supply the marginal liquidity, with no free redeemable backing or other funding available at the common start. Use the same still-cancellable request in both histories.
Compare an impairment-first history with a settlement-first history. Once the loss is recognized, each history can stop at its impairment snapshot. Keep the loss admissible in both. Use flat rates, zero fee and quantities for which the measured conversions divide exactly in both histories. Prices may be fractional.
Measure the passive holder’s quoted assets immediately before and immediately after each impairment. Compare those two decreases.
Record held savings shares less the two pending savings aggregates in savings units, alongside the separate maxWithdraw liquidity quote. A negative savings balance after these deductions exposes the funding gap. The regression verdict uses the difference in holder losses. [H:138,271,439–440; F:35–46,57–60]

**Short histories.** Use at most five mutating calls per history. Snapshots and advancing the shared environment are observations or inputs.
Keep role holders distinct from the user except in a stated alias case. Freeze unrelated balances, clocks, prices and configuration. [B:135–142; H:439–457]

- P-10: compare the owner’s combined savings mark before and after the same-timestamp impairment.
- P-11: start unpaused with the same registered holder, no prior redeems, zero fee and sufficient liquidity. On one branch request, pause, impair, unpause, fill. On the other pause, impair, unpause, request, fill. Use identical share quantities, timestamps and admissible loss. Compare actual owner proceeds. [R:36,52,56–59]
- P-12: establish a fallback credit, pause if needed, impair, then claim once with a receiver able to accept. Include pre-existing credits when measuring the amount paid. [N:524–535,733–739]
- P-13/P-14: request, vary the relevant price or set the next fee, then settle the same eligible head. For P-14 compare to a branch without the rate change. [R:42–45,56–59]
- P-15–P-17/P-38: choose k from two through four. Compare one call with k calls from the same snapshot. Use the same total quantity, fixed prices and enough capacity or liquidity in both histories. For P-38 each gross request must meet its minimum.
  Use exact accumulated floors or ceilings under T-6. Compare like units. Include splits with zero mint, zero asset proceeds or a fee-only entry. A result for k up to four has that bound. [H:275,421,449; R:45,52,57,59]
- P-18: branch at zero supply, donate to spPRIME on one branch, submit and fully fill the identical first deposit in both. Run each donation asset separately. Donations do not entitle the first minter to other owners’ outstanding assets. [R:5,40–45,69; H:420]
- P-19: allow the model to return its actual fee-free rounded share quantity, including zero on a valid positive deposit. Do not require that a request owns shares merely because it has an ID. The strict regression tests total loss of the funded entitlement. T-5 still describes the sleeve’s quote. [F:392; H:403,421,449]
- P-25/P-29: inspect request IDs, owners and remainders across calls. For P-29 partially fill, try the old whole amount, then retry with the current remainder. Preserve the fresh remainder across the failed call. [F:268–277; H:274]
- P-26/P-35: count members before and after a confirmed renunciation. For recovery, an available admin grants the role to a distinct eligible replacement. Test a funded cancellation head for the operator and unpause for the unpauser.
  If admin membership itself reaches zero, identify loss of the regrant path. An absent warden prevents status restoration. Describe both as dependencies on honest provisioning. [AC:137–180; H:198,441]
- P-30: use identical owner status, request, sleeve price and route in both worlds. Change only whether the authorized operator is that owner. Cancel, process, and compare the original owner’s proceeds. [N:606–612,698–707]
- P-31/P-33: bind the EOA’s nonce, owner, spender, value, deadline, chain and verifying address. Use one pre-state and the same signature bytes for the paired executions.
  For a signer with code, exercise revert, fewer than 32 bytes and wrong decoded magic, plus a successful ABI-encoded correct magic value with trailing bytes. Keep the signature validator’s reply independent of the vault’s decision. [H:163; V:674–692,1037–1077]
- P-36: branch from the same stored chi and rho. Pause one branch. Move both clocks to the same later time before impairment, then compare the same share quantity at nowChi. Include a nonflat rate. [R:31–36; H:278]

**Bounds.** State the queue iteration and visit bound on every verdict that reaches a processor. Earlier runs used three iterations and reported at most three fills or four visited entries.
Use one-head steps and cross-call induction to extend a result only when initialization and preservation are separately established. A funded eligible call is a progress guarantee conditional on invocation, with no promise of scheduling. [H:174–181,273–274; B:138–141]

Share the same deterministic _rpow model in every unit. For a per-second base at or above RAY model growth at or above RAY, monotone over elapsed time and admissible base, with factor RAY at zero elapsed time and for flat rate.
Validate the summary against actual arithmetic on the stated domain or label the proof conditional. Preserve possible arithmetic failures or state the elapsed-time and representability bounds.
Units without that summary silently pruned intervals beyond roughly sixteen seconds. [H:64–69,178–181,457–458; V:1091–1118]

For blocked deposit heads test operator cancellation or restored registration before asking for progress. A zero-capacity visit still checks registration at a live head. [N:591–601; V:339–350]

Use positive quantities only where they define the promise, such as a minimum, a live cancellation remainder or a claim that must pay.
Independently exercise zero budgets, tombstones, rounded-zero deposit requests, a full-fee redeem, and positive fills with zero output. Report infeasible cases with the model condition that excludes them. [H:403,421,449; V:337–350,431–445,529–553]
The only permitted numerical tolerances are T-1 through T-7. Use T-8 for strict accounting and T-4 for the loss conversion. Report new counterexamples separately from the prior campaign. [B:135–142; N:527–535,625–630]

## 7. Known issues and accepted behaviours

F denotes SPARK_FINDINGS.md. “Yes” covers the local behaviour named in the row. Operational and cosmetic exclusions are marked dropped. [F:345–354]

| ID | Summary and source lines | Status | Checkable | Property |
|---|---|---|---|---|
| SPK-01 / C1 / PLB-01 / TOBA-05 | Self-funded settlement shifts a loss to remaining holders. TOBA-05 concerns the operator's budget units. [F:32–46,381] | finding, Low | yes | P-08 |
| SPK-02 / C4(b) / PLA-01 / TOBA-02 | Zero-allowance third-party zero transfers can succeed, even from zero. Log consequences are outside scope. [F:115–126,383] | finding, Info | yes, revert only | P-09 |
| SPK-03 / C2 / C3 / C4(a) | Downstream pricing and pooled-custody exposure cover ECB-01/02/03/04/05, FFY-02, PLA-03, PLB-03 and TOBA-01. [F:155–176,382–383] | finding, Info | no | — |
| SPK-04 / C6 / FFY-01 / ECA-03 / PLA-02 | Controller units and refill mismatch. The direct savings TAKER restriction is local. [F:216–233,385] | finding, Info | no, integration | P-32 (local restriction) |
| SPK-05 / C12 / TOBA-04 / TOBA-07 / TOBB-03 | A stale full cancel reverts. Logs omit the initiator. [F:267–277,394] | finding, Info | yes, race only | P-29 (retry) |
| SPK-06 / C13 / TOBA-06 / TOBB-04 / PLA-04 | Material discrepancies cover pooling, stored chi, VSR bounds, token semantics and pause scope. Other wording nits were dropped. [F:298–304,395–406] | finding, Info | no, documentation | — |
| M-01 / L-17 | Shared backing and pre-impair ordering are known. P-08 tests who bears the loss. [F:357,377] | known | yes | P-08 |
| M-02 | Queue settlement requires a role holder. [F:358] | known | yes | P-26, P-35 |
| M-03 / L-01 / L-02 | NONE transfer rights, prospective VSR bounds and prospective fee caps. [F:359,361–362] | design | yes | — |
| M-04 | Cross-release storage incompatibility. [F:360] | design | no | — |
| L-03 / L-14 / L-15 | Impairment dust, frozen capacity and stray balances were triaged out. [F:363,374–375] | dropped | yes | — |
| L-04 / L-05 / L-06 | Fee ordering, blocked deposit head and subminimum redemption. [F:364–366] | known | yes | — |
| L-07 / C10 / C11 | Queue dust, zero-share requests and minimum units. Includes PSH-02, TOBA-03, PLA-05, TOBB-02(b), INV-01, TOBB-01 and TOBB-02(a). [F:367,392–393] | known | yes, economic effects | P-15–P-17, P-19, P-28 |
| L-08 / L-10 / C7 / ECA-02 | Getter gas, dependency compromise and external shared-buffer starvation exceed scope. [F:368,370,386] | known | no | — |
| L-09 | Receiver blacklisting is modelled. Global USDC pause is outside scope. [F:369] | known | yes, receiver | P-23, P-24 |
| L-11 / L-18 | Writable callbacks under trusted dependencies and overflow-horizon concerns were dropped. [F:371,378] | dropped | no | — |
| L-12 / L-13 | Permit binding and unrestricted registration signalling. [F:372–373] | dropped | yes, local state | P-31, P-33 |
| L-16 | Conditional solvency depends on administered VSR and backing earnings. [F:376] | known | yes, conditional | P-37 |
| C12 / PLB-02 | Redeems cannot be cancelled. [F:394] | design | yes | — |
| C5 / ECA-01 / C8 / ECA-04 / ECA-05 / XRY-01 / XRY-02 | Historical proxies, role topology, external losses, tag order and layouts are operational. [F:384,387,408] | dropped | no | — |
| C9 / PSH-01 | Fee-on-transfer assets are outside the USDC model. [F:388–391] | dropped | no | — |
| C14 / XRY-03 / FFY-03 / #106 / P-DIF-03 | Positive coverage and a corrected approval mock supplied no new finding. [F:407,410–413] | dropped | no | — |

## 8. What the previous run already covers

- Of 88 properties, 79 verified, seven violated and two partially verified. The seven violations were graded Informational. Sixty verified properties have a separate inventory. [U:5–17; H:138–144]
- Verified categories include ledgers, compliance, request gates, short-call FIFO, capacity, per-fill value bounds, fees, balances, allowances and claims. [U:35–78,80–116,129–138]
- F01 exposed pooled backing. F02–F05 and F07 reproduced design choices. F06 measured impairment dust. The two partials concerned permit binding and cancelled-head skipping. [H:138–151,159–164]
- The earlier proofs of queue processing covered at most three fills per call. Seven units also pruned longer accrual intervals. [H:174–182]
