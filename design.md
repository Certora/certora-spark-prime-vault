# spPRIME (`SparkPrimeVault`): intended behaviour

Target: `sparkdotfi/spark-prime-vault`, tag `v1.0.0-beta.2`, commit `a8f3d62`, contract `src/SparkPrimeVault.sol:SparkPrimeVault` (Solidity 0.8.34, UUPS, `AccessControlEnumerableUpgradeable`).

Source tags:
- `[NatSpec L]` = `src/ISparkPrimeVault.sol`, line L. First source of intent.
- `[README L]` = `README.md`, line L. Second source of intent.
- `[CODE L]` = `src/SparkPrimeVault.sol`, line L. Code comments are the third source of intent. A code line without a comment shows what the code does, not what it should do.
- `[ASSUMPTION]` = no source. A reasoned reading that a reviewer should confirm.

This file describes intent only. It holds no findings and no recommendations.

---

## 1. Overview

1. spPRIME is an upgradeable (UUPS) ERC-20 vault token. Its price is an administered rate accumulator (`chi`, `vsr`), not the assets the vault holds. [README 3, 5] [CODE 76]
2. Users deposit the underlying asset (USDC). The vault deposits it at once into an ERC-4626 savings vault (spUSDC, spark-vaults-v2 v1.0.1) and queues the request. [README 3, 10, 40, 42]
3. Deposits, deposit cancellations and redemptions go through three asynchronous FIFO queues. `OPERATOR_ROLE` processes them. [README 3, 73]
4. There are three units:
   - **Asset units**: units of the underlying asset. spPRIME `decimals` equals the asset's `decimals`. [README 7] [CODE 191]
   - **Savings shares**: shares of the savings vault. Deposit and cancellation requests are in savings shares. [NatSpec 49-50]
   - **Vault shares** (spPRIME): balances, `totalSupply`, redeem requests and `maxCapacity`. [NatSpec 49-50, 576]
5. Claimable balances are in asset units. [NatSpec 1080-1085]
6. **RAY** = 1e27 scales `chi`, `vsr`, `minVSR`, `maxVSR` and `MAX_VSR`. **WAD** = 1e18 scales `redeemFeeRate`, `maxRedeemFeeRate` and `MAX_REDEEM_FEE` (1%). [CODE 84-88, 122-133]
7. The asset value of `s` vault shares is `s × nowChi() / RAY`, rounded down. [README 33] [NatSpec 1087-1093]
8. `totalAssets()` is the value owed to holders at the administered rate. It is not the assets held. The vault's savings-share balance does not track it. [README 5]
9. Every account has a compliance status: `NONE`, `REGISTERED` or `FROZEN`. [NatSpec 17-38]

## 2. Actors and roles

The admin of every role is `DEFAULT_ADMIN_ROLE`, because the contract never sets another role admin. A member can renounce its own role. [CODE 193] [ASSUMPTION: OpenZeppelin `AccessControl` defaults] Role members can be enumerated on chain. [README 138]

| Role or status | Functions | Power | Limits |
|---|---|---|---|
| `DEFAULT_ADMIN_ROLE` | `setMaxRedeemFeeRate`, `setMinDeposit`, `setMinDepositCancellation`, `setMinRedeem`, `setVSRBounds`, `upgradeToAndCall`, `grantRole`, `revokeRole` | Parameters, bounds, upgrades, role membership [README 125] [CODE 209] | Max fee ≤ `MAX_REDEEM_FEE` [CODE 216]; `RAY ≤ minVSR ≤ maxVSR ≤ MAX_VSR` [NatSpec 512]; minimums nonzero [NatSpec 487, 495, 503]. No other power unless it grants itself a role. |
| `LOSS_MANAGER_ROLE` | `impair` | Lowers `chi` to realize a loss [README 126] | Only while paused; `0 < assets ≤ totalAssets()`; `totalSupply > 0` [NatSpec 526-530]. Cannot raise `chi`. Changes nothing else. [README 126] [CODE 252-265] |
| `TAKER_ROLE` | `take` | Moves any savings shares the vault holds to itself, including pending backing [README 69, 130] | At most the vault's savings-share balance [CODE 272-275]. Savings shares only: it cannot move asset tokens or vault shares. [NatSpec 544-550] |
| `WARDEN_ROLE` | `setAccountStatus` | Sets `NONE`, `REGISTERED` or `FROZEN` on any account [NatSpec 556-563] | Not for `address(0)` or the vault [NatSpec 559] |
| `OPERATOR_ROLE` | `setCapacity`, `setVSR`, the three `processPending*`, `requestDepositCancellation` for any request | Capacity, rate, queue processing, forced cancellation [README 128-129] [NatSpec 792-796] | Capacity ≤ `type(uint128).max` [NatSpec 574]; `vsr` in `[minVSR, maxVSR]` at set time [CODE 307-308]; deposit and redeem processing only when not paused [NatSpec 592, 623]. Fills follow queue order and go to the request owner. It cannot choose a recipient. [NatSpec 46-47] |
| `REDEEM_FEE_SETTER_ROLE` | `setRedeemFeeRate` | Fee rate for later redeem requests [README 131] | Rate ≤ `maxRedeemFeeRate` at set time [NatSpec 643]. Does not touch queued requests. [README 57] |
| `PAUSER_ROLE` | `pause` | Stops deposit and redeem requests and their processing [NatSpec 655-656] | Cannot unpause. Cancellations, claims, transfers, `take` and `drip` stay open. [README 82] |
| `UNPAUSER_ROLE` | `unpause` | Reopens them [NatSpec 664-667] | Cannot pause. Cannot undo `chi == 0`. [NatSpec 530-535] |
| `NONE` (default status) | `transfer`, `transferFrom`, `claim`, `approve`, `permit`, `drip`, `requestRegistration` | Holds, sends and receives spPRIME; claims [NatSpec 19-23] | No requests; cannot self-cancel; deposits not filled; payouts become claimable [NatSpec 19-23] |
| `REGISTERED` | The `NONE` functions, plus `requestDeposit`, `requestRedeem`, `requestDepositCancellation` on its own requests | Full use; minted shares; direct payouts [NatSpec 24-27] | Minimum amounts [NatSpec 686, 702, 720]; deposit and redeem requests only when not paused |
| `FROZEN` | `approve`, `permit`, `drip`, `requestRegistration` | None over funds [NatSpec 28-32] | No requests; no transfer as sender, receiver or caller; no `claim` as caller or owner. Payouts become claimable and stay there while frozen. [NatSpec 28-32] [README 91] |
| Anyone | `requestRegistration`, `drip`, `approve`, `permit`, views; `claim` when caller and owner are not `FROZEN`; `initialize` once on a fresh proxy | Signal, accrual, approvals, trigger a claim for its owner [README 136] [NatSpec 674-680, 732-738] | `claim` always pays the owner, never the caller. `requestRegistration` changes no state. [NatSpec 677, 733] |

## 3. External dependencies and assumptions

The savings vault is spark-vaults-v2 v1.0.1 (spUSDC). It is not an arbitrary ERC-4626. [README 10]

- **A-1** The savings vault is spark-vaults-v2 v1.0.1. Its asset is the vault's asset. Any other savings vault needs a review from first principles. [README 10] [CODE 185-188]
- **A-2** `savings.redeem(shares, receiver, owner)` succeeds for any amount up to `maxRedeem(owner)`, including zero shares and shares worth zero assets. [README 16, 102]
- **A-3** `savings.maxWithdraw(vault)` assets and `savings.maxRedeem(vault)` shares can be redeemed in full in the same transaction. [README 17, 100]
- **A-4** The savings vault has no deposit or exit fee. `convertToAssets`, `convertToShares` and the executed amounts agree up to rounding. The full asset amount reaches the receiver. [README 18, 98]
- **A-5** The savings share price never decreases. [README 19, 99]
- **A-6** `savings.redeem` is synchronous and pays an arbitrary receiver in the same call. [README 20, 101]
- **A-7** `savings.deposit` accepts the vault as caller and receiver. It reverts if the vault holds the savings vault's TAKER role, or if the deposit exceeds the savings vault's deposit cap. [README 21, 97]
- **A-8** The asset's `transfer` succeeds for any amount, including zero. [README 25, 102]
- **A-9** The asset is an honest ERC-20. It moves exact amounts, charges no transfer fee and does not rebase. [README 18] [ASSUMPTION]
- **A-10** A transfer of the asset to one specific receiver can revert (this models a USDC blacklist). A savings redeem to that receiver then reverts. Transfers to the vault and to the savings vault never revert. [README 63, 65] [ASSUMPTION for the last sentence]
- **A-11** The savings vault rounds `deposit`, `redeem`, `convertToShares` and `convertToAssets` down, in its own favour. A deposit of `a` assets mints at most `convertToShares(a)` shares. A redeem of `s` shares pays at most `convertToAssets(s)` assets, and less by under one asset unit. [ASSUMPTION: ERC-4626 rounding; README 18 says "agree up to rounding"]
- **A-12** Inside one block the savings share price is constant. Deposits, redemptions, transfers and donations do not move it. [ASSUMPTION]
- **A-13** Savings view functions (`convertToAssets`, `convertToShares`, `maxRedeem`, `maxWithdraw`, `balanceOf`, `asset`) do not revert. [ASSUMPTION]
- **A-14** Neither the asset nor the savings vault calls back into the vault. The ERC-1271 call in `permit` is a static call. [CODE 1055-1057] [ASSUMPTION for the first sentence]
- **A-15** The savings vault uses its unlimited asset allowance from the vault only inside `deposit`, and only for the deposited amount. [CODE 205] [ASSUMPTION]
- **A-16** Magnitudes are realistic: the asset supply and the savings-share supply fit in 128 bits, and `nowChi()` is at most 2^128. Capacity is capped at `type(uint128).max` for the same reason. [NatSpec 574-575] [ASSUMPTION]

## 4. State and units

| Variable | Meaning | Unit | Source |
|---|---|---|---|
| `_depositRequests` | Deposit queue. Each entry: owner, timestamp, unfilled savings shares | savings shares | [CODE 108] [NatSpec 44-56] |
| `_depositCancellationRequests` | Cancellation queue, same shape | savings shares | [CODE 109] |
| `_redeemRequests` | Redeem queue, same shape (net of fee) | vault shares | [CODE 110] |
| `savings`, `asset` | Savings vault and underlying asset | address | [CODE 112-113] |
| `paused` | Pause flag | bool | [CODE 115] |
| `decimals`, `name`, `symbol` | Token metadata; `decimals` = asset decimals | — | [CODE 117-120, 191] |
| `rho` | Time of the last drip | unix seconds | [CODE 122] |
| `chi` | Rate accumulator at `rho`. The current value is `nowChi()` | RAY | [CODE 123] [NatSpec 849-858] |
| `vsr` | Per-second compounding factor | RAY | [CODE 124] [NatSpec 859-864] |
| `minVSR`, `maxVSR` | Bounds checked when `vsr` is set | RAY | [CODE 125-126] |
| `maxCapacity` | Supply ceiling used to size deposit fills | vault shares | [CODE 128] [NatSpec 572-576] |
| `minDeposit` | Minimum per `requestDeposit` | asset units | [CODE 129] [NatSpec 875] |
| `minDepositCancellation` | Minimum per partial cancellation | savings shares | [CODE 130] [NatSpec 877-882] |
| `minRedeem` | Minimum per `requestRedeem`, fee included | vault shares | [CODE 131] [NatSpec 884] |
| `redeemFeeRate`, `maxRedeemFeeRate` | Live fee rate and the bound checked when it is set | WAD | [CODE 132-133] |
| `totalSupply`, `balanceOf` | spPRIME ledger. `balanceOf[vault]` is the redeem escrow | vault shares | [CODE 135, 149] [README 58] |
| `totalClaimable`, `claimableAssetsOf` | Assets owed to owners whose payout fell back to the vault | asset units | [CODE 137, 152] [README 75] |
| `pendingDepositSavingsShares` | Sum of unfilled deposit requests | savings shares | [CODE 139] [NatSpec 896] |
| `pendingCancelledDepositSavingsShares` | Sum of unfilled cancellation requests | savings shares | [CODE 140] [NatSpec 898-903] |
| `pendingRedeemShares` | Sum of unfilled redeem requests, escrowed in the vault | vault shares | [CODE 141] [README 58] |
| `processedDepositCount`, `processedDepositCancellationCount`, `processedRedeemCount` | Head index of each queue | count | [CODE 143-145] [README 74] |
| `accountStatusOf` | `NONE`, `REGISTERED`, `FROZEN` | enum | [CODE 147] |
| `nonces`, `allowance` | Permit nonces and ERC-20 allowances | count, vault shares | [CODE 150, 154-155] |
| Inherited state | Role members and admins, initializer version, implementation address | — | [CODE 75, 922-924] |

Derived values:
- `nowChi()` = `chi` accrued to the current block at `vsr`. [NatSpec 1104-1108]
- `totalAssets()` = value of `totalSupply` at `nowChi()`. [README 5] [NatSpec 1117-1121]
- `availableCapacity()` = `maxCapacity − totalSupply`, floored at zero. [README 44]
- `availableLiquidAssets()` = `savings.maxWithdraw(vault)`. [CODE 910-912]
- **Free backing** = `savings.balanceOf(vault) − pendingDepositSavingsShares − pendingCancelledDepositSavingsShares`, as a signed number of savings shares. [ASSUMPTION: a name for the quantity README 5, 59 and 69 describe]
- **Net backing margin** = value of `savings.balanceOf(vault)` at the savings price + `asset.balanceOf(vault)` − `totalSupply × nowChi / RAY` − value of the two pending savings totals at the savings price − `totalClaimable`. All products exact, before any floor. [ASSUMPTION: a name for the vault's local solvency, README 5]

## 5. Components and flows

### 5.1 Rate accumulator and impairment

- **Entry points:** `drip`, `setVSR`, `impair`; views `nowChi`, `convertToAssets`, `convertToShares`, `totalAssets`, `assetsOf`.
- **Who:** `drip` anyone, paused or not [README 82, 136]. `setVSR` `OPERATOR_ROLE`, paused or not [README 115]. `impair` `LOSS_MANAGER_ROLE`, only while paused [NatSpec 526].
- **Effects:**
  1. Yield accrues continuously at `vsr`, compounding every second. [README 31]
  2. `drip` compounds `chi` by `vsr` over the time since `rho`, then sets `rho` to now. A second drip in the same block changes nothing. [NatSpec 770-777] [CODE 720]
  3. `nowChi()` returns the value `drip` would store, without writing. Every conversion uses `nowChi()`. [README 33] [NatSpec 1104-1108]
  4. `drip` runs inside `setVSR`, `impair`, `requestDeposit`, `requestRedeem` and the three `process*` functions. `requestDepositCancellation` does not drip. [README 32]
  5. `setVSR` accepts only `minVSR ≤ vsr ≤ maxVSR`. It drips first, so the old rate applies up to the current block. The new rate applies only to later time. [NatSpec 582] [CODE 307-310]
  6. At initialization `chi = vsr = minVSR = maxVSR = RAY`: zero yield. [README 34]
  7. `impair(assets)` drips, then sets `chi = (totalAssets() − assets) × RAY / totalSupply`, so that `totalAssets()` falls by `assets`. [NatSpec 523-529]
  8. `impair` changes `chi` only. It does not touch balances, queues, pending sums or claimables. [CODE 252-265]
  9. `impair` of the full `totalAssets()` sets `chi` to zero. `convertToShares` then reverts. Only an upgrade undoes this. [NatSpec 530-536]
  10. Gains are not booked on chain. Holders earn only through `vsr`. [README 36]
  11. A real loss in the backing does not move `chi` until `impair` runs. Until then every conversion uses the pre-loss `chi`. [README 36] [CODE 914-920]
- **Value attribution over time:**
  - Holders and queued redeemers: their value follows `nowChi()`. They earn `vsr` and absorb every `impair`, pro rata per vault share that exists when `impair` runs. [README 36, 58]
  - Queued depositors and cancellers: their claims are in savings shares. `chi` changes and `impair` do not change them. [README 43, 52] [CODE 252-265]
  - Claimants: their claims are fixed asset amounts. `chi` and `impair` do not change them. [CODE 991-992]
  - The vault is paused before `impair` so that deposit and redeem requests and their processing cannot front-run the write-down. [README 36]
- **Rounding:**
  - `_rpow` rounds each step to the nearest RAY unit, ties up. `drip` and `nowChi` then floor the new `chi`. [CODE 723, 929, 1099-1117]
  - `convertToAssets` and `convertToShares` round down, in favour of the vault. [NatSpec 1089, 1098]
  - `impair` floors twice: once in `totalAssets()`, once in the new `chi`. The write-down is never less than the amount. Holders lose the rounding (T-5). [NatSpec 527-528] [CODE 258-262]

### 5.2 Deposit queue

- **Entry points:** `requestDeposit(assets, referral)`, `processPendingDeposits(maxSavingsShares, maxRequests)`, `setCapacity`.
- **Who:**
  - `requestDeposit`: a `REGISTERED` caller, not paused, `assets ≥ minDeposit`. [NatSpec 685-686]
  - `processPendingDeposits`: `OPERATOR_ROLE`, not paused. [NatSpec 592-593]
  - `setCapacity`: `OPERATOR_ROLE`, paused or not. [NatSpec 572]
- **Effects:**
  1. A deposit has two steps. The assets go to the savings vault at request time. Vault shares are minted later, when there is capacity. [README 40]
  2. `requestDeposit` drips, pulls exactly `assets` from the caller and deposits them into the savings vault for the vault. It appends one request owned by the caller, holding exactly the savings shares minted. `pendingDepositSavingsShares` rises by the same amount. [README 42] [NatSpec 682-688] [CODE 504-514]
  3. Processing drips, then visits entries in queue order from the head. It visits at most `maxRequests` entries, counting fully cancelled ones. [NatSpec 591-601]
  4. The savings shares filled in one call are at most `maxSavingsShares`, and at most the available capacity converted to assets at `nowChi()` and then to savings shares. [NatSpec 593-594] [README 44]
  5. Each fill values the savings shares in assets at the savings price, then converts that value to vault shares at `nowChi()`. It mints those shares to the request owner. [README 45]
  6. The last processed request can be partly filled. It then stays at the head. A fully filled entry is deleted and the head moves past it. [NatSpec 597] [README 45, 74] [CODE 366]
  7. Fully cancelled entries (zero shares) are skipped, even with zero budget or zero capacity. [NatSpec 594-596]
  8. A visited non-cancelled entry whose owner is not `REGISTERED` makes the call revert. The operator must cancel that request first. [NatSpec 596-597] [README 45]
  9. Fills never push `totalSupply` above `maxCapacity`. [NatSpec 573]
  10. Filled savings shares stay in the vault. They stop being pending-deposit backing. [CODE 358-362]
- **Value attribution over time:**
  - Between request and fill, the depositor keeps the savings yield on her savings shares. [README 43]
  - She does not earn `vsr` and does not absorb an `impair` that happens before her fill. [CODE 252-265, 355-356]
  - At the fill she becomes a holder at the `nowChi()` of the fill. After the fill, her shares bear later impairments like any other share. [README 45]
  - The backing of pending deposits is pooled. `take` and redeem fills can use it. The claim stays recorded in savings shares. [README 5, 59, 69]
- **Rounding:**
  - Savings shares to assets rounds down (savings vault, A-11). Assets to vault shares rounds down. [NatSpec 1098]
  - Both favour the vault and its holders. The depositor loses at most T-2.
  - The capacity conversion rounds down twice, so a fill never takes the supply above the capacity. [README 44] [NatSpec 573]

### 5.3 Deposit-cancellation queue

- **Entry points:** `requestDepositCancellation(requestId, savingsShares)`, `processPendingDepositCancellations(maxSavingsShares, maxRequests)`.
- **Who:**
  - `requestDepositCancellation`: the request owner if `REGISTERED`, or `OPERATOR_ROLE` for any owner and any status. Paused or not. [NatSpec 700-702]
  - `processPendingDepositCancellations`: `OPERATOR_ROLE`, paused or not. [NatSpec 608-609]
- **Effects:**
  1. The deposit request must exist and have unfilled shares. The amount is at most the unfilled shares. [NatSpec 702-703]
  2. A partial cancellation moves at least `minDepositCancellation`. A full cancellation has no minimum. [NatSpec 702-704] [CODE 550-556]
  3. The amount moves from the deposit request to a new cancellation entry with the same owner. [NatSpec 697-699] [README 49]
  4. `pendingDepositSavingsShares` falls and `pendingCancelledDepositSavingsShares` rises by the same amount. [CODE 547-548]
  5. A full cancellation removes the deposit request. Its entry stays in place with zero shares until processing skips it. A partial one keeps the rest and its place in the queue. [NatSpec 704-707] [README 50-51]
  6. The request does not drip and touches no other deposit entry. [NatSpec 705-707]
  7. Processing drips, then redeems the queued savings shares for the owner, in queue order. It is limited by `maxSavingsShares`, `maxRequests` and `savings.maxRedeem(vault)`. The last request can be partly filled and then stays at the head. [NatSpec 609-611]
  8. Payout follows §5.5. [NatSpec 611-612]
  9. Neither function uses `convertToShares`. Both still work when `chi == 0`. [CODE 374-411, 520-559]
- **Value attribution over time:** the canceller receives what the savings vault pays for her savings shares at the fill, with all savings yield accrued while queued. She earns no `vsr` and bears no impairment. The backing is pooled: `take` may move it, and the refund then waits for liquidity. Cancellation stays available while paused, so depositors can exit during a pause. [README 52, 69, 82] [CODE 252-265, 401]
- **Rounding:** the vault adds no rounding of its own. The savings vault's redeem rounding applies (A-11). Strict on the vault side (T-6).

### 5.4 Redeem queue and redeem fee

- **Entry points:** `requestRedeem(shares)`, `processPendingRedeems(maxShares, maxRequests)`, `setRedeemFeeRate`.
- **Who:**
  - `requestRedeem`: a `REGISTERED` caller, not paused, `shares ≥ minRedeem`. The minimum is checked before the fee. [NatSpec 719-720]
  - `processPendingRedeems`: `OPERATOR_ROLE`, not paused. [NatSpec 623-624]
  - `setRedeemFeeRate`: `REDEEM_FEE_SETTER_ROLE`, paused or not. [NatSpec 642-643]
- **Effects:**
  1. `requestRedeem` drips and moves `shares` from the caller to the vault. [NatSpec 721]
  2. It burns `fee = ceil(shares × redeemFeeRate / WAD)` at once. It queues `shares − fee` for the caller. [NatSpec 722] [README 57]
  3. The fee rate is the one in force at request time. No fee is taken at fill time. Later rate changes do not touch queued requests. [README 57]
  4. `pendingRedeemShares` rises by the queued amount. The vault holds the queued shares in escrow. [README 58]
  5. Redeem requests cannot be cancelled (D-7).
  6. Processing drips, then visits entries in order. It is limited by `maxShares`, `maxRequests` and `convertToShares(availableLiquidAssets())`, read again before each request. [NatSpec 624-626]
  7. With zero liquidity, the call succeeds and fills nothing. [CODE 433]
  8. Each fill burns the escrowed shares. It converts their value at `nowChi()` to savings shares, rounding down. It redeems those savings shares for the owner. [NatSpec 626-630]
  9. The owner receives at most the value of the burned shares. Rounding stays with the vault. [NatSpec 627-628] [CODE 443]
  10. The last processed request can be partly filled and then stays at the head. [NatSpec 625-626]
  11. Payout follows §5.5.
- **Value attribution over time:**
  - A queued redeemer stays a holder until her fill. Her escrowed shares earn `vsr` and absorb `impair`. [README 58]
  - She is paid at the `nowChi()` of her fill, not of her request. [NatSpec 626-628]
  - A change of the savings share price between request and fill does not change the asset value paid. It changes only how many savings shares are redeemed. [README 59]
  - Redeem fills are sized on pooled backing, including the backing of pending deposits and cancellations. [README 59, 69] [CODE 431]
- **Rounding:**
  - The fee rounds up, in favour of the vault (T-4).
  - Burned shares to assets, assets to savings shares and the savings redeem all round down. All three favour the vault. The redeemer loses at most T-3. [NatSpec 627-628] [A-11]

### 5.5 Payouts, fallback to claimable, `claim`

- **Entry points:** the payout step of both payout queues; `claim(owner)`.
- **Who:** `claim` is permissionless, paused or not. It reverts if the caller or the owner is `FROZEN`. [NatSpec 734-736] [README 82]
- **Effects:**
  1. If the owner is `REGISTERED` at processing time, the vault first tries a direct redeem to the owner. [README 63]
  2. If the owner is not `REGISTERED`, or the direct redeem reverts, the vault redeems to itself. It credits `claimableAssetsOf[owner]` and `totalClaimable` with exactly the assets received. [README 63] [CODE 986-992]
  3. A failing owner therefore cannot block the queue. [README 63]
  4. If the redeem to the vault also reverts, the whole `process*` call reverts. [README 65]
  5. `claim(owner)` sends all of `claimableAssetsOf[owner]` to the owner, never to another address. It zeroes the owner's claim and lowers `totalClaimable` by the same amount. [NatSpec 733-738]
  6. `claim` reverts if there is nothing to claim or the asset transfer fails. A failed claim keeps the credit. [NatSpec 735-736]
  7. There is no sweep. Claims of an owner who can never receive are recoverable only by upgrade. [NatSpec 737-738]
- **Value attribution over time:** a claim is a fixed asset amount, held as asset tokens in the vault. It earns nothing and loses nothing. `take` moves savings shares only, so it cannot reach claimable assets. [CODE 271-280, 989-992]
- **Rounding:** none added by the vault. Strict (T-7).

### 5.6 Liquidity and `take`

- **Entry points:** `take(savingsShares)`; view `availableLiquidAssets`.
- **Who:** `TAKER_ROLE`, paused or not. [README 69, 82]
- **Effects:**
  1. `take` sends the stated savings shares to the caller. The amount is in savings shares, not assets. [NatSpec 544-550]
  2. `take` can use any savings shares the vault holds, including the backing of pending deposits and cancellations. [README 69, 130]
  3. `take` reverts above the vault's savings-share balance. [CODE 272-275]
  4. `take` changes no ledger, queue, claimable balance or `chi`. The vault's liabilities do not move. [CODE 271-280]
  5. Redeem fills are sized on the savings vault's `maxWithdraw` for the vault. Cancellation fills are sized on its `maxRedeem`. [README 100]
  6. Capital returns to the vault as savings shares transferred to it. No vault function is needed for that. [ASSUMPTION]
- **Value attribution over time:** `take` moves no recorded value between claimant classes. It lowers the liquidity available to every exit until the capital returns. Losses on taken capital reach holders only through `impair`. [README 5, 36, 69]
- **Rounding:** none.

### 5.7 Pause and unpause

- **Entry points:** `pause`, `unpause`.
- **Who:** `PAUSER_ROLE`, `UNPAUSER_ROLE`, paused or not. [README 80]
- **Effects:**
  1. Each call sets the pause flag and nothing else. [CODE 473-485]
  2. While paused, `requestDeposit`, `requestRedeem`, `processPendingDeposits` and `processPendingRedeems` revert. [README 81]
  3. While paused, these stay open: `requestDepositCancellation`, `processPendingDepositCancellations`, `claim`, `take`, `drip`, `setAccountStatus`, all setters, transfers and approvals. [README 82] [NatSpec 655-657]
  4. `impair` works only while paused. [README 83]
- **Value attribution over time:**
  - `chi` keeps accruing during a pause. [README 82] [CODE 926-931]
  - While paused no vault share can be minted or burned. So an impairment applies to the share set that existed at the pause. [README 36, 81]
  - Pending deposits can still leave through cancellation during a pause. Pending redeems cannot be filled or cancelled during a pause. [README 81-82]
- **Rounding:** none.

### 5.8 Account status

- **Entry points:** `setAccountStatus`, `requestRegistration`.
- **Who:** `WARDEN_ROLE` for `setAccountStatus`, paused or not. Anyone for `requestRegistration`. [README 87]
- **Effects:**
  1. `setAccountStatus` sets any address except `address(0)` and the vault. Those two always stay `NONE`. [NatSpec 556-560]
  2. `requestRegistration` changes no state. [NatSpec 677]
  3. The status is read when the action happens: at request time, fill time, payout time and claim time. [NatSpec 24-32] [CODE 347, 978]
  4. A status change moves no balance, claim or request. [CODE 286-294]
  5. Vault shares are minted only to `REGISTERED` owners. Direct payouts go only to `REGISTERED` owners. [NatSpec 24-27]
- **Value attribution over time:** a status never changes the amount an account is owed. It changes the route (direct payment or claimable) and the timing. A `FROZEN` account keeps its balance and its claim value. Its shares keep following `chi`. Its payouts become claimable but cannot be claimed while `FROZEN`. [NatSpec 28-32] [README 89-91]
- **Rounding:** none.

### 5.9 ERC-20 and `permit`

- **Entry points:** `transfer`, `transferFrom`, `approve`, two `permit` variants.
- **Who:** anyone, paused or not. `transfer` and `transferFrom` need a non-`FROZEN` sender and receiver, and `transferFrom` a non-`FROZEN` caller. [README 7, 82] [NatSpec 30]
- **Effects:**
  1. Transfers to `address(0)` or to the vault revert. [README 7]
  2. A transfer moves the exact amount and leaves `totalSupply` unchanged. It needs a sufficient balance. [CODE 1015-1031]
  3. `transferFrom` by a spender other than the sender needs an allowance of at least the amount. A finite allowance falls by the amount. A maximum allowance does not change. [CODE 642-652]
  4. `transferFrom` where the caller is the sender needs no allowance (D-21). [CODE 642]
  5. `approve` sets the caller's allowance for a spender. It has no status check. [CODE 615-621]
  6. `permit` sets an allowance from an EIP-712 signature. It works until the deadline, included. The owner cannot be `address(0)`. It uses the owner's current nonce and raises it by one. [NatSpec 748-756] [CODE 671-676]
  7. The signed message binds owner, spender, value, nonce, deadline, chain id, vault address, token name and version. [CODE 97-99, 678-690, 1037-1047]
  8. An owner without code signs with a 65-byte ECDSA signature that recovers to the owner. An owner with code must return the ERC-1271 magic value from a static call. [NatSpec 750] [README 7] [CODE 1049-1078]
  9. `totalSupply` changes only by a mint in a deposit fill, the fee burn in a redeem request and the burn in a redeem fill. [CODE 362, 441, 577]
- **Value attribution over time:** a transfer moves value one for one. The holder at the time bears every move of `chi`. [README 33]
- **Rounding:** none.

### 5.10 Admin configuration

Each setter checks its input only (D-1, D-2). Each setter changes only its own parameter; `setVSR` also drips.

| Parameter | Setter and role | Input check | Source |
|---|---|---|---|
| `maxCapacity` | `setCapacity`, `OPERATOR_ROLE` | At most `type(uint128).max` | [README 110] [NatSpec 574-575] |
| `minDeposit` | `setMinDeposit`, `DEFAULT_ADMIN_ROLE` | Nonzero | [README 111] [NatSpec 487-488] |
| `minDepositCancellation` | `setMinDepositCancellation`, `DEFAULT_ADMIN_ROLE` | Nonzero | [README 112] [NatSpec 495-496] |
| `minRedeem` | `setMinRedeem`, `DEFAULT_ADMIN_ROLE` | Nonzero | [README 113] [NatSpec 503-504] |
| `minVSR`, `maxVSR` | `setVSRBounds`, `DEFAULT_ADMIN_ROLE` | `RAY ≤ minVSR ≤ maxVSR ≤ MAX_VSR` (100% a year) | [README 114] [NatSpec 511-513] |
| `vsr` | `setVSR`, `OPERATOR_ROLE` | Inside the current bounds | [README 115] [NatSpec 581-583] |
| `maxRedeemFeeRate` | `setMaxRedeemFeeRate`, `DEFAULT_ADMIN_ROLE` | At most `MAX_REDEEM_FEE` (1%) | [README 116] [NatSpec 478-480] |
| `redeemFeeRate` | `setRedeemFeeRate`, `REDEEM_FEE_SETTER_ROLE` | At most `maxRedeemFeeRate` | [README 117] [NatSpec 642-643] |

- A parameter change applies to later actions only. It does not reprice a queued request. [README 57] [NatSpec 583]
- `setCapacity` below `totalSupply` only stops deposit fills. It burns nothing (D-19). [NatSpec 573]
- Rounding: none.

### 5.11 Initialization and upgrade

- **Entry points:** `initialize`, `upgradeToAndCall`, role grants and revocations.
- **Who:** `initialize` once, on the proxy. The implementation cannot be initialized. [NatSpec 445] [CODE 166-168] `upgradeToAndCall`: `DEFAULT_ADMIN_ROLE` only. [CODE 208-209]
- **Effects:**
  1. `initialize` reads the asset from the savings vault and the decimals from the asset. [NatSpec 445] [CODE 185-191]
  2. It sets `chi = vsr = minVSR = maxVSR = RAY` and `rho = now`. [NatSpec 446-447] [README 34]
  3. It grants `DEFAULT_ADMIN_ROLE` to the admin, sets the three nonzero minimums and approves the savings vault for the asset without limit. [NatSpec 447-449] [CODE 193-205]
  4. After initialization the vault is not paused, the capacity is zero, both fee rates are zero and the supply is zero. [CODE 115, 128-135]
  5. Storage-layout compatibility across upgrades is out of scope.
- **Value attribution over time / rounding:** not applicable.

## 6. Intended invariants

- **I-1** `totalSupply` equals the sum of all balances. [CODE 1023]
- **I-2** The vault's own balance equals `pendingRedeemShares`. [README 58]
- **I-3** `pendingDepositSavingsShares` equals the sum of unfilled shares of deposit entries at or after the head. [README 75] [NatSpec 896]
- **I-4** `pendingCancelledDepositSavingsShares` equals the same sum for the cancellation queue. [README 75] [NatSpec 898-903]
- **I-5** `pendingRedeemShares` equals the same sum for the redeem queue. [README 75] [NatSpec 905-906]
- **I-6** `totalClaimable` equals the sum of `claimableAssetsOf`, frozen owners included. [README 75]
- **I-7** The vault's asset balance is at least `totalClaimable`. Donations may create an excess. [README 63] [NatSpec 1080-1085] [ASSUMPTION for "at least"]
- **I-8** Each head counter is at most its queue length. Every entry before the head has zero shares. [README 74]
- **I-9** Head counters and queue lengths never decrease. Within a queue, an earlier live request is filled before a later one. [README 73-74] [ASSUMPTION for "never decrease"]
- **I-10** A request's unfilled shares never increase after creation. [NatSpec 49-50] [ASSUMPTION]
- **I-11** A request's owner never changes. A cancellation entry has the owner of its deposit request. All proceeds of a request go to its owner, directly or as a claim. [NatSpec 46-47, 697-699, 732-738]
- **I-12** `RAY ≤ minVSR ≤ maxVSR ≤ MAX_VSR`. [NatSpec 512]
- **I-13** `RAY ≤ vsr ≤ MAX_VSR`. The live `vsr` need not be inside the live bounds (D-1). Accrual never lowers `chi`. [NatSpec 512-513, 851-853] [CODE 241, 307]
- **I-14** `maxRedeemFeeRate ≤ MAX_REDEEM_FEE` and `redeemFeeRate ≤ MAX_REDEEM_FEE`. The live fee need not be at most the live maximum (D-2). [NatSpec 479-480] [CODE 216, 465]
- **I-15** `minDeposit`, `minDepositCancellation` and `minRedeem` are nonzero. [NatSpec 449, 487, 495, 503]
- **I-16** `maxCapacity ≤ type(uint128).max` and `totalSupply ≤ type(uint128).max`. [NatSpec 574-575]
- **I-17** `address(0)` and the vault have status `NONE`. [NatSpec 559]
- **I-18** `chi` changes only through accrual (never down) and `impair` (never up). [NatSpec 851-855] [README 126]
- **I-19** Inside one block, `nowChi()` changes only through `impair`. In particular `setVSR` and `drip` do not change it. [NatSpec 582, 1104-1108] [ASSUMPTION]
- **I-20** A `FROZEN` account's balance does not change. Its claim does not decrease. [NatSpec 28-32]
- **I-21** Shares are minted only to `REGISTERED` owners. Direct asset payouts go only to `REGISTERED` owners. [NatSpec 22-27, 611-612]
- **I-22** A deposit fill that starts with `totalSupply ≤ maxCapacity` ends with `totalSupply ≤ maxCapacity`. [NatSpec 573]
- **I-23** An account's balance falls only by its own action, or by a spender's action within the allowance it granted. The vault's escrow falls only through queue burns. [README 7] [ASSUMPTION: standard ERC-20]
- **I-24** `totalSupply` changes only through deposit fills, redeem-request fee burns and redeem fills. While paused, it does not change. [README 36, 45, 57, 59, 81]
- **I-25** A redeem fill pays at most the value, at `nowChi()`, of the shares it burns. A deposit fill mints shares worth, at `nowChi()`, at most the asset value of the savings shares it consumes. [NatSpec 627-628, 1098] [CODE 355-356]
- **I-26** Inside one block, no function except `take` lowers the net backing margin (§4). [README 5, 59, 63] [ASSUMPTION: the margin is not a documented quantity; the statement follows from "rounding stays with the vault" and exact credits]
- **I-27** Free backing (§4) falls only through `take` and redeem fills. [README 5, 59, 69] [ASSUMPTION for "only"]

## 7. Accepted tolerances

These are the only tolerances a property may use. Each bound follows by arithmetic from the documented rounding direction of the divisions named.

- **T-1 Conversions.** `convertToAssets` and `convertToShares` return the exact value rounded down. The result is below the exact value by less than one unit. [NatSpec 1089, 1098]
- **T-2 Deposit fill, per fill.** Let `a` be `savings.convertToAssets` of the savings shares consumed. The shares minted are worth at most `a` at `nowChi()`. They fall short of `a` by less than `nowChi() / RAY + 1` asset units. Favours the vault and existing holders. [README 45] [NatSpec 1098] [CODE 355-356]
- **T-3 Redeem fill, per fill.** The assets paid, directly or as a claim, are at most `convertToAssets` of the burned shares. They fall short of it by less than the asset value of one savings share plus one asset unit. Favours the vault ("rounding stays with the vault"). [NatSpec 626-628] [README 59] [CODE 443-445] [A-11]
- **T-4 Redeem fee.** The fee is `shares × redeemFeeRate / WAD` rounded up. It exceeds the exact value by less than one vault share. It never exceeds the requested shares. A zero rate costs zero. [NatSpec 722] [README 57]
- **T-5 Impairment.** After `impair(L)`, `totalAssets()` is at most the post-drip `totalAssets()` minus `L`. It is below that by less than `totalSupply / RAY + 1` asset units. [NatSpec 527-528] [CODE 258-262] (README 36 says "decremented by `assets_`" with no tolerance; see Q-2.)
- **T-6 Cancellation fill.** Strict, no tolerance on the vault side: the owner receives, directly or as a claim, exactly what the savings vault pays for the cancelled savings shares. [README 52] [CODE 401, 974-995]
- **T-7 Fallback credit and `claim`.** Strict, no tolerance: the credit equals the assets received, and `claim` pays exactly the recorded claim. [README 63-64] [NatSpec 733]
- **T-8 Request recording.** Strict, no tolerance: a deposit request records exactly the savings shares received, and a cancellation moves exactly the requested savings shares. [README 42, 49]
- **T-9 Capacity.** Strict, no tolerance on overshoot: deposit fills never push `totalSupply` above `maxCapacity`. No source bounds the capacity left unused by rounding. [NatSpec 573]
- **T-10 Accrual.** No tolerance on direction: accrual never lowers `chi`. No source bounds the precision of the compounding. No property may compare `chi` with an exact real-valued result, or split accrual with single accrual. [NatSpec 772-774] [CODE 1099-1117]
- **T-11 Split fills and split requests.** Strict, no tolerance: splitting one fill into k fills, or one redeem request into k requests, never mints, pays or saves more in total than the whole. Each part obeys T-2, T-3 or T-4 on its own, so k parts lose less than k times the per-part bound. No source gives a tighter cumulative bound. [NatSpec 597, 625-626] [derived from T-2, T-3, T-4]
- **T-12 Transfers, allowances, nonces, net backing margin.** Strict, no tolerance. [README 7]
- **T-13 Savings vault.** The savings vault's executed amounts are below its `convert*` results by less than one unit (A-11). [README 18] [ASSUMPTION for "one unit"]

## 8. Lifecycle matrix

"OK" = allowed if the other preconditions hold (role, amounts, balances). "R" = reverts. Column "Status of" says whose status the cells refer to. For role-gated rows the caller's status has no effect.

| Function | Status of | Not paused: NONE | REG | FROZEN | Paused: NONE | REG | FROZEN | Source |
|---|---|---|---|---|---|---|---|---|
| `requestDeposit` | caller | R | OK | R | R | R | R | [NatSpec 685] [README 81] |
| `requestRedeem` | caller | R | OK | R | R | R | R | [NatSpec 719] [README 81] |
| `requestDepositCancellation` by owner | owner (= caller) | R | OK | R | R | OK | R | [NatSpec 700-702] |
| `requestDepositCancellation` by operator | owner | OK | OK | OK | OK | OK | OK | [NatSpec 700-702] |
| `processPendingDeposits` (visited non-cancelled entry) | owner | R | OK | R | R | R | R | [NatSpec 592, 596] |
| `processPendingDepositCancellations` | owner | OK, claim | OK, direct or claim | OK, claim | OK, claim | OK, direct or claim | OK, claim | [NatSpec 608-612] |
| `processPendingRedeems` | owner | OK, claim | OK, direct or claim | OK, claim | R | R | R | [NatSpec 623, 629-630] |
| `claim` | caller and owner | OK | OK | R | OK | OK | R | [NatSpec 734-736] |
| `transfer` | sender and receiver | OK | OK | R | OK | OK | R | [README 7, 82] |
| `transferFrom` | caller, sender and receiver | OK | OK | R | OK | OK | R | [README 7, 82] |
| `approve`, `permit` | — | OK | OK | OK | OK | OK | OK | [README 136] [CODE 615-621] |
| `requestRegistration`, `drip` | — | OK | OK | OK | OK | OK | OK | [NatSpec 676] [README 82] |
| `impair` (`LOSS_MANAGER_ROLE`) | — | R | R | R | OK | OK | OK | [NatSpec 526] [README 83] |
| `take`, `setAccountStatus`, `setCapacity`, `setVSR`, `setRedeemFeeRate`, admin setters, `pause`, `unpause`, `upgradeToAndCall`, role functions (role) | — | OK | OK | OK | OK | OK | OK | [README 82] [CODE 215-313, 464-485] |
| `initialize` | — | OK once on a fresh proxy, then R | | | | | | [NatSpec 445] [CODE 166-168] |

Row group: state `chi == 0` after a full impairment. The vault is paused when it enters this state. Other preconditions as above.

| Function | Behaviour at `chi == 0` | Source |
|---|---|---|
| `convertToShares` | Reverts | [NatSpec 530-532] |
| `convertToAssets`, `totalAssets`, `assetsOf` | Return zero | [CODE 914-916, 944-946] |
| `drip`, `setVSR` | OK. `chi` stays zero | [CODE 723] |
| `impair` | Reverts: `totalAssets()` is zero, so no nonzero amount fits | [CODE 254, 258-260] |
| `processPendingDeposits` | Does not revert at a `REGISTERED` head. Mints nothing, because the capacity in savings shares is zero. Still skips cancelled entries. Still reverts at a non-`REGISTERED` head | [CODE 326-329, 341, 347, 350]; NatSpec says it reverts (Q-3) |
| `processPendingRedeems` | Reverts once it visits a request with a nonzero budget. Succeeds as a no-op with an empty queue, zero `maxShares` or zero `maxRequests` | [CODE 428-431] |
| `requestDeposit`, `requestRedeem` | OK when not paused. No conversion is used. No source states the intent (Q-3) | [CODE 495-518, 561-588] |
| `requestDepositCancellation`, `processPendingDepositCancellations` | OK. Neither uses `convertToShares` | [CODE 374-411, 520-559] |
| `claim`, `transfer`, `transferFrom`, `approve`, `permit`, `take`, `setAccountStatus`, `pause`, `unpause`, setters | OK as in the main matrix | [CODE 594-710] |
| Recovery | Only through a contract upgrade | [NatSpec 533-535] [README 36] |

Also: with `totalSupply == 0`, `impair` reverts. [NatSpec 529-530]

## 9. Documented design choices

Each item looks like a defect but is intended. A property must not assert the opposite of one of these.

- **D-1** `setVSRBounds` does not re-check the live `vsr`. The live `vsr` can sit outside new bounds until the operator sets it again. [NatSpec 512-513]
- **D-2** `setMaxRedeemFeeRate` does not re-check the live fee. The live fee can exceed the new cap until it is set again. [NatSpec 479-480]
- **D-3** `NONE` accounts can hold, send and receive spPRIME, and claim. Only requests, mints and direct payouts need `REGISTERED`. [NatSpec 19-23] [README 89, 135]
- **D-4** A visited non-`REGISTERED`, non-cancelled deposit entry makes `processPendingDeposits` revert until the operator cancels it. [NatSpec 596-597] [README 45, 89]
- **D-5** A balance below `minRedeem` cannot be redeemed. The minimum is checked before the fee. [NatSpec 720] [README 56]
- **D-6** Pending deposit and cancellation backing is pooled. `take` and redeem fills can use it. `availableLiquidAssets()` includes it. [README 5, 59, 69, 130] [CODE 910-912]
- **D-7** Redeem requests cannot be cancelled. Only deposits have a cancellation entry point. [CODE 520-559] [NatSpec 697-714]
- **D-8** `chi` can fall through `impair`. A full impairment sets `chi` to zero and makes `convertToShares` revert. Only an upgrade undoes it. [NatSpec 530-536] [README 36]
- **D-9** There is no sweep of stray assets or of claims that can never be paid. `take` can move donated savings shares. [NatSpec 545-549, 737-738]
- **D-10** `impair` writes down only vault shares, including the redeem escrow. It does not write down pending deposit or cancellation claims or claimables. [CODE 252-265] [README 36, 58]
- **D-11** Gains are not booked. Holders earn only `vsr`. Across blocks, accrual can raise the liability faster than the backing earns. [README 36]
- **D-12** Cancellations stay open while paused. `requestDepositCancellation` does not drip. [NatSpec 700, 705] [README 32, 82]
- **D-13** The operator can cancel any pending deposit, whatever the owner's status and without the owner's consent. The refund still goes to the owner. [NatSpec 700-702] [README 49, 91]
- **D-14** The fee is burned at request time. Its rate is fixed then. [README 57] [NatSpec 722]
- **D-15** Fully cancelled entries stay in the deposit queue with zero shares until processing skips them. A partially filled request stays at the head. [NatSpec 705-707] [README 45, 51]
- **D-16** `claim` is permissionless for non-frozen callers and always pays the owner. [NatSpec 733-738] [README 64]
- **D-17** Processing with zero liquidity succeeds and fills nothing (redeems: zero `maxWithdraw`; cancellations: zero `maxRedeem`). [CODE 383-384, 433] [NatSpec 609-610, 624-625]
- **D-18** `FROZEN` balances stay in `totalSupply`, keep following `chi` and count toward capacity. `FROZEN` claims stay in the vault and cannot be claimed while `FROZEN`. [NatSpec 28-32] [README 91]
- **D-19** The capacity only sizes deposit fills. The operator may set it below the current supply; the available capacity is then zero. [README 44, 110] [CODE 906-908]
- **D-20** `approve` and `permit` have no status check. A `FROZEN` account can still set allowances; it still cannot move shares. [README 136] [CODE 615-621]
- **D-21** A `transferFrom` where the caller is the sender needs no allowance. [CODE 642]
- **D-22** `drip`, transfers, approvals, `claim`, `take`, setters and `setAccountStatus` stay available while paused. `chi` keeps accruing during a pause. [README 82]

## 10. Open questions and documentation conflicts

- **Q-1 `vsr` bounds.** README 35: "`vsr` must stay within `[minVSR, maxVSR]`." NatSpec 512-513: the live `vsr` is not changed even if it falls outside new bounds. README 115 and 117 only describe setter input checks. The code follows the NatSpec [CODE 236-246]. NatSpec wins (D-1).
- **Q-2 Impairment exactness.** README 36: `impair` rewrites `chi` "so that `totalAssets` is decremented by `assets_`". NatSpec 527-528 gives an integer formula, which floors twice. The code follows the NatSpec [CODE 258-262]. T-5 states the bound. A positive remainder can still yield `chi == 0`.
- **Q-3 Processing at `chi == 0`.** NatSpec 530-532 and README 36 say deposit and redeem processing revert after a full impairment. The code reverts redeem processing at its first fill step. Deposit processing does not revert at a `REGISTERED` head; it mints nothing [CODE 326-329, 350]. When not paused, `requestDeposit` and `requestRedeem` are still accepted. No source states the intent for new requests at `chi == 0`.
- **Q-4 Queued deposit custody.** README 43: queued depositors earn yield "since the vault holds their savings shares". README 5, 59 and 69: that backing is pooled and `take` can move it. The code pools it [CODE 271-280, 431, 910-912]. No source ranks a depositor's claim against holders when the pool is short.
- **Q-5 Depositor exit.** README 82: cancellations stay open "so unfrozen depositors can always exit". README 89 and NatSpec 700-702: `NONE` owners cannot self-cancel, and every exit needs `OPERATOR_ROLE` processing. The code follows README 89 [CODE 535-539, 374-378].
- **Q-6 `chi()` meaning.** NatSpec 850: `chi()` "returns the current rate accumulator value". The code returns the value at `rho`; `nowChi()` is current [CODE 123, 926-931] [NatSpec 1104-1108].
- **Q-7 Standard ERC-20.** README 7: "a standard ERC-20". The code runs `_transfer` before the allowance check [CODE 640-652]. A zero-amount `transferFrom` by any caller, from any non-`FROZEN` address including `address(0)`, succeeds with no allowance. No intent source states whether that is wanted.
- **Q-8 Pause and front-running.** README 36: pausing first stops requests and processing "so they cannot front-run the impairment". Transfers and `convertToAssets` stay live while paused [CODE 623-638, 914-919]. No source says who absorbs a loss that happened off chain before the pause, when processing ran between the loss and the pause. In particular, a redeem filled before the pause out of savings shares that back pending deposits leaves the pending claim untouched by `impair` (D-6, D-10).
- **Q-9 Loss larger than holder value.** No source says who absorbs a loss on taken capital that exceeds `totalAssets()`, or that hits backing owed to pending deposits and cancellations (D-6, D-10).
- **Q-10 Zero-share requests.** `minDeposit` is in asset units and `minRedeem` is checked before the fee. A deposit records whatever the savings vault mints, which can be zero. A redeem queues the shares minus the fee, which can be zero. A zero-share deposit entry is treated like a cancelled one and cannot be cancelled [CODE 341, 508-514, 531, 575-581]. No source says whether such requests are intended.
- **Q-11 `maxCapacity` meaning.** NatSpec 872: "Returns the maximum total supply of shares." README 110 and 44: it sizes deposit fills, and available capacity is floored at zero. The code follows the README: the capacity can be set below the supply (D-19) [CODE 300-304, 906-908].
- **Q-12 Initialization and roles.** NatSpec 443-449 says `initialize` "initializes the vault implementation". The code locks the implementation and initializes the proxy [CODE 166-168]. The README roles table [README 125] omits that `DEFAULT_ADMIN_ROLE` also administers every role.
