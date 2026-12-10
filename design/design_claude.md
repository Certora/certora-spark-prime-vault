<!-- file: design.md -->
# spPRIME (SparkPrimeVault) — intended behaviour

Target: `sparkdotfi/spark-prime-vault`, tag `v1.0.0-beta.2`, commit `a8f3d62`, contract `src/SparkPrimeVault.sol:SparkPrimeVault`.

Source tags:
- `[NatSpec L]` = `src/ISparkPrimeVault.sol`, line L. First source of intent.
- `[README L]` = `README.md`, line L. Second source of intent.
- `[CODE L]` = `src/SparkPrimeVault.sol`, line L. Code comments are the third source of intent. Code lines without a comment show what the code does, not what it should do.
- `[ASSUMPTION]` = no source. The author states it so that a model can respect it.

This file describes intent only. It holds no findings and no recommendations.

---

## 1. Overview

1. spPRIME is an upgradeable (UUPS) ERC-20 vault token. Its value is set by an administered rate accumulator, not by the assets the vault holds. [README 3, 5] [CODE 76]
2. Users deposit the underlying asset (USDC). The vault deposits it at once into an ERC-4626 savings vault (spUSDC) and queues the request. [README 40, 42]
3. Deposits, deposit cancellations and redemptions go through three asynchronous FIFO queues. `OPERATOR_ROLE` processes them. [README 3, 73]
4. **Asset units**: units of the underlying asset. `decimals` of spPRIME equals the asset's `decimals`. [README 7] [CODE 191]
5. **Savings shares**: shares of the savings vault. Pending deposit and cancellation amounts are in savings shares. [NatSpec 49-50]
6. **Vault shares** (spPRIME, "shares"): balances, `totalSupply`, redeem requests and `maxCapacity`. [NatSpec 49-50, 576]
7. **RAY** = 1e27. `chi`, `vsr`, `minVSR`, `maxVSR` and `MAX_VSR` are in RAY. [CODE 84-85, 122-126]
8. **WAD** = 1e18. `redeemFeeRate`, `maxRedeemFeeRate` and `MAX_REDEEM_FEE` (1%) are in WAD. [CODE 86-88, 132-133]
9. The value of `s` shares is `s × nowChi / RAY`, rounded down. [README 33] [NatSpec 1087-1093]

## 2. Actors and roles

The admin of every role is `DEFAULT_ADMIN_ROLE`, because the contract never sets another role admin. [CODE 193] [ASSUMPTION: OpenZeppelin `AccessControl` default]

| Role or status | Functions | Power | Limits |
|---|---|---|---|
| `DEFAULT_ADMIN_ROLE` | `setMaxRedeemFeeRate`, `setMinDeposit`, `setMinDepositCancellation`, `setMinRedeem`, `setVSRBounds`, `upgradeToAndCall`, `grantRole`, `revokeRole` | Parameters, bounds, upgrades, role membership [README 125] [CODE 209] | Max fee ≤ `MAX_REDEEM_FEE` [CODE 216]; `RAY ≤ minVSR ≤ maxVSR ≤ MAX_VSR` [NatSpec 512]; minimums nonzero [NatSpec 487, 495, 503] |
| `LOSS_MANAGER_ROLE` | `impair` | Writes `chi` down to realize a loss [README 126] | Only while paused; `0 < assets ≤ totalAssets()`; `totalSupply > 0` [NatSpec 526-530]. Cannot raise `chi` [README 126] |
| `TAKER_ROLE` | `take` | Moves any savings shares the vault holds to itself, including pending backing [README 69, 130] | Amount ≤ vault savings-share balance [CODE 272-275] |
| `WARDEN_ROLE` | `setAccountStatus` | Sets `NONE`, `REGISTERED` or `FROZEN` [NatSpec 556-563] | Not for `address(0)` or the vault [NatSpec 559] |
| `OPERATOR_ROLE` | `setCapacity`, `setVSR`, `processPendingDeposits`, `processPendingDepositCancellations`, `processPendingRedeems`, `requestDepositCancellation` (any request) | Capacity, rate, queue processing, forced cancellation [README 128-129] [NatSpec 792-796] | Capacity ≤ `type(uint128).max` [NatSpec 574]; `vsr` in `[minVSR, maxVSR]` at set time [CODE 307-308]; deposit and redeem processing only when not paused [NatSpec 592, 623] |
| `REDEEM_FEE_SETTER_ROLE` | `setRedeemFeeRate` | Redeem fee rate [README 131] | Rate ≤ `maxRedeemFeeRate` [NatSpec 643] |
| `PAUSER_ROLE` | `pause` | Stops deposit and redeem requests and their processing [NatSpec 655-656] | Cancellations stay open [NatSpec 656-657] |
| `UNPAUSER_ROLE` | `unpause` | Restarts them [NatSpec 664-667] | — |
| `NONE` (default status) | `transfer`, `transferFrom`, `claim`, `approve`, `permit` | Holds, sends and receives spPRIME; claims [NatSpec 19-23] | No requests; cannot self-cancel; deposits not filled; payouts become claimable [NatSpec 19-23] |
| `REGISTERED` | `requestDeposit`, `requestRedeem`, `requestDepositCancellation` (own request), plus the `NONE` functions | Full use; direct payouts [NatSpec 24-27] | Minimum amounts [NatSpec 686, 702, 720] |
| `FROZEN` | `approve`, `permit`, `requestRegistration`, `drip` | None on balances [NatSpec 28-32] | No requests, no transfers as sender, receiver or caller, no `claim` as caller or owner [NatSpec 28-32] |
| Anyone | `requestRegistration`, `drip`, `approve`, `permit`, views; `renounceRole` for a role the caller holds | Signal, accrual, approvals [README 136] [NatSpec 674-680] | `requestRegistration` changes no state [NatSpec 677] [ASSUMPTION: `renounceRole` from OpenZeppelin] |

## 3. External dependencies and assumptions

- **A-1** The savings vault is spark-vaults-v2 v1.0.1. Any other savings vault needs a review from first principles. [README 10]
- **A-2** `savings.redeem(shares, receiver, owner)` succeeds for any amount, including zero shares and shares worth zero assets. [README 16, 102]
- **A-3** `savings.maxWithdraw(vault)` assets and `savings.maxRedeem(vault)` shares can be redeemed in full in the same transaction. [README 17, 100]
- **A-4** The savings vault has no deposit or exit fee. `convertToAssets`, `convertToShares` and the executed amounts agree up to rounding. The full asset amount reaches the receiver. [README 18, 98]
- **A-5** The savings share price never decreases. [README 19, 99]
- **A-6** `savings.redeem` is synchronous and pays an arbitrary receiver. [README 20, 101]
- **A-7** `savings.deposit` accepts the vault as caller and receiver. It reverts if the vault holds the savings vault's TAKER role, or if the deposit exceeds the savings vault's deposit cap. [README 21, 97]
- **A-8** The asset's `transfer` succeeds for any amount, including zero. [README 25, 102]
- **A-9** The asset is an honest ERC-20 that moves exact amounts. [README 18] [ASSUMPTION]
- **A-10** A transfer of the asset to one specific receiver can revert (this models a USDC blacklist). The savings vault's redeem to that receiver then reverts. A redeem to the vault itself does not revert. [README 63, 65] [CODE 986-987] [ASSUMPTION for "to the vault does not revert"]
- **A-11** The savings vault rounds `deposit`, `redeem`, `convertToShares` and `convertToAssets` down, in its own favour. A deposit of `a` assets mints at most `convertToShares(a)` shares. A redeem of `s` shares pays at most `convertToAssets(s)` assets, and at least that value minus one asset unit. [ASSUMPTION: ERC-4626 rounding; README 18 says "agree up to rounding"]
- **A-12** Savings view functions (`convertToAssets`, `convertToShares`, `maxRedeem`, `maxWithdraw`, `balanceOf`, `asset`) do not revert. [ASSUMPTION]
- **A-13** Inside one transaction, the savings share price changes only by rounding that the savings vault keeps on the vault's own deposits and redeems. [ASSUMPTION]
- **A-14** Neither the asset nor the savings vault calls back into spPRIME. [ASSUMPTION]
- **A-15** `savings.asset()` is the asset, fixed at initialization. [CODE 185-188]

## 4. State and units

| Variable | Meaning | Unit | Source |
|---|---|---|---|
| `_depositRequests` | Deposit queue. Each entry: owner, timestamp, unfilled savings shares | savings shares | [CODE 108] [NatSpec 44-56] |
| `_depositCancellationRequests` | Cancellation queue | savings shares | [CODE 109] |
| `_redeemRequests` | Redeem queue | vault shares | [CODE 110] |
| `savings`, `asset` | Savings vault and underlying asset | address | [CODE 112-113] |
| `paused` | Pause flag | bool | [CODE 115] |
| `decimals`, `name`, `symbol` | Token metadata; `decimals` = asset decimals | — | [CODE 117-120, 191] |
| `rho` | Time of last drip | unix seconds | [CODE 122] |
| `chi` | Rate accumulator at `rho` (not the current value; see `nowChi`) | RAY | [CODE 123] [NatSpec 849-858] |
| `vsr` | Per-second compounding factor | RAY | [CODE 124] [NatSpec 859-864] |
| `minVSR`, `maxVSR` | Bounds for `setVSR` input | RAY | [CODE 125-126] |
| `maxCapacity` | Supply ceiling for deposit fills | vault shares | [CODE 128] [NatSpec 572-576] |
| `minDeposit` | Minimum per `requestDeposit` | asset units | [CODE 129] [NatSpec 875] |
| `minDepositCancellation` | Minimum per partial cancellation | savings shares | [CODE 130] [NatSpec 877-882] |
| `minRedeem` | Minimum per `requestRedeem`, fee included | vault shares | [CODE 131] [NatSpec 884] |
| `redeemFeeRate`, `maxRedeemFeeRate` | Live fee rate and its admin cap | WAD | [CODE 132-133] |
| `totalSupply`, `balanceOf` | spPRIME ledger | vault shares | [CODE 135, 149] |
| `totalClaimable`, `claimableAssetsOf` | Assets owed to owners whose payout fell back to the vault | asset units | [CODE 137, 152] [README 75] |
| `pendingDepositSavingsShares` | Sum of unfilled deposit requests | savings shares | [CODE 139] [NatSpec 896] |
| `pendingCancelledDepositSavingsShares` | Sum of unfilled cancellation requests | savings shares | [CODE 140] [NatSpec 898-903] |
| `pendingRedeemShares` | Sum of unfilled redeem requests (escrowed in the vault) | vault shares | [CODE 141] [README 58] |
| `processed*Count` | Head index of each queue | count | [CODE 143-145] [README 74] |
| `accountStatusOf` | `NONE`, `REGISTERED`, `FROZEN` | enum | [CODE 147] |
| `nonces`, `allowance` | Permit nonces and ERC-20 allowances | count / vault shares | [CODE 150, 154-155] |

Derived values:
- `nowChi` = `chi` accrued to the current block at `vsr`. [NatSpec 1104-1108]
- `totalAssets()` = value of `totalSupply` at `nowChi`. It is the value owed to holders, not the assets held. [README 5] [NatSpec 1117-1121]
- `availableCapacity()` = `maxCapacity − totalSupply`, floored at zero. [README 44]
- `availableLiquidAssets()` = `savings.maxWithdraw(vault)`. [CODE 910-912]

## 5. Components and flows

### 5.1 Rate accumulator and impairment

- **Entry points:** `drip`, `setVSR`, `impair`; views `nowChi`, `convertToAssets`, `convertToShares`, `totalAssets`.
- **Who:** `drip` anyone, paused or not [README 82, 136]. `setVSR` `OPERATOR_ROLE` [README 115]. `impair` `LOSS_MANAGER_ROLE`, only while paused [NatSpec 526].
- **Effects:**
  1. `drip` compounds `chi` by `vsr` over the time since `rho`, then sets `rho` to now. A second drip in the same block changes nothing. [NatSpec 770-777] [CODE 720]
  2. `drip` runs inside `setVSR`, `impair`, `requestDeposit`, `requestRedeem` and the three `process*` functions. `requestDepositCancellation` does not drip. [README 32]
  3. `setVSR` drips first, so the old rate applies up to the current block. The new rate applies only to later time. [NatSpec 582]
  4. `setVSR` accepts only `minVSR ≤ vsr ≤ maxVSR`. [CODE 307-308]
  5. `impair(assets)` drips, then sets `chi` so that `totalAssets()` falls by `assets`: `chi = (totalAssets() − assets) × RAY / totalSupply`. [NatSpec 523-529]
  6. `impair` changes `chi` only. It does not touch balances, queues, pending sums or claimables. [CODE 252-265]
  7. `impair` of the full `totalAssets()` sets `chi` to zero. `convertToShares` then reverts. Only an upgrade undoes this. [NatSpec 530-536]
  8. Gains are not booked on-chain. Holders earn only through `vsr`. [README 36]
- **Value attribution over time:**
  - Holders and queued redeemers: their value follows `nowChi`. They earn `vsr` and absorb every `impair`. [README 36, 58]
  - Queued depositors and cancellers: their claims are in savings shares. `chi` changes and `impair` do not change them. [README 43, 52] [CODE 252-265]
  - Claimants: their claims are fixed asset amounts. `chi` and `impair` do not change them. [CODE 991-992]
- **Rounding:**
  - `drip` rounds the new `chi` down, in favour of the vault. [CODE 723]
  - `convertToAssets` and `convertToShares` round down. [NatSpec 1089, 1098]
  - `impair` floors twice: once in `totalAssets()`, once in the new `chi`. Holders lose the rounding (T-5). [NatSpec 527-528] [CODE 258-262]

### 5.2 Deposit queue

- **Entry points:** `requestDeposit(assets, referral)`, `processPendingDeposits(maxSavingsShares, maxRequests)`, `setCapacity`.
- **Who:**
  - `requestDeposit`: a `REGISTERED` caller, not paused, `assets ≥ minDeposit`. [NatSpec 685-686]
  - `processPendingDeposits`: `OPERATOR_ROLE`, not paused. [NatSpec 592-593]
- **Effects:**
  1. `requestDeposit` drips, pulls `assets` from the caller, deposits them into the savings vault for the vault, and appends one request owned by the caller. The request holds the savings shares minted. `pendingDepositSavingsShares` rises by the same amount. [README 42] [NatSpec 682-688]
  2. Processing visits entries in queue order from the head. It visits at most `maxRequests` entries. It fills at most `maxSavingsShares` savings shares. It mints at most the available capacity. [NatSpec 591-594]
  3. Each fill converts savings shares to assets at the savings price, then to vault shares at `nowChi`. It mints those shares to the request owner. [README 45]
  4. The last processed request can be partly filled. It stays at the head. [NatSpec 597] [CODE 366]
  5. Fully cancelled entries (zero shares) are skipped, even with zero budget or zero capacity. [NatSpec 594-596]
  6. A visited non-cancelled entry whose owner is not `REGISTERED` makes the call revert. The operator must cancel that request first. [NatSpec 596-597] [README 45]
  7. Fills never push `totalSupply` above `maxCapacity`. [NatSpec 573]
- **Value attribution over time:**
  - Between request and fill, the depositor keeps the savings yield on her savings shares. [README 43]
  - She does not earn `vsr` and does not absorb `impair` before her fill. [CODE 252-265, 355-356]
  - At the fill she becomes a holder at the `nowChi` of the fill. [README 45]
  - The backing of pending deposits is pooled: `take` and redeem fills can use it. [README 5, 59, 69]
- **Rounding:**
  - Savings shares to assets rounds down (savings vault). [A-11]
  - Assets to vault shares rounds down. [NatSpec 1098]
  - Both favour the vault and its holders. The depositor loses at most T-2.

### 5.3 Deposit-cancellation queue

- **Entry points:** `requestDepositCancellation(requestId, savingsShares)`, `processPendingDepositCancellations(maxSavingsShares, maxRequests)`.
- **Who:**
  - `requestDepositCancellation`: the request owner if `REGISTERED`, or `OPERATOR_ROLE` for any owner and any status. Paused or not. [NatSpec 700-702]
  - `processPendingDepositCancellations`: `OPERATOR_ROLE`, paused or not. [NatSpec 608-609]
- **Effects:**
  1. A request moves `savingsShares` of a pending deposit to a new cancellation entry with the same owner. [NatSpec 697-699] [README 49]
  2. The amount is at most the unfilled shares. A partial cancellation moves at least `minDepositCancellation`. [NatSpec 702-704]
  3. A full cancellation removes the deposit request. A partial one keeps the rest and its place in the queue. [NatSpec 704-705] [README 50]
  4. `pendingDepositSavingsShares` falls and `pendingCancelledDepositSavingsShares` rises by the same amount. [CODE 547-548]
  5. The request does not drip and touches no other deposit entry. [NatSpec 705-707]
  6. Processing redeems the queued savings shares for the owner, in queue order. It is limited by `maxSavingsShares`, `maxRequests` and `savings.maxRedeem(vault)`. The last request can be partly filled. [NatSpec 609-611]
  7. Payout follows §5.5. [NatSpec 611-612]
- **Value attribution over time:** the canceller receives what the savings vault pays for her savings shares at the fill, with all savings yield accrued while queued. `chi` and `impair` do not change her claim. [README 52] [CODE 252-265, 401]
- **Rounding:** the vault adds no rounding of its own. The savings vault's redeem rounding applies (A-11). Strict (T-8).

### 5.4 Redeem queue and redeem fee

- **Entry points:** `requestRedeem(shares)`, `processPendingRedeems(maxShares, maxRequests)`, `setRedeemFeeRate`.
- **Who:**
  - `requestRedeem`: a `REGISTERED` caller, not paused, `shares ≥ minRedeem`. The minimum is checked before the fee. [NatSpec 719-720]
  - `processPendingRedeems`: `OPERATOR_ROLE`, not paused. [NatSpec 623-624]
- **Effects:**
  1. `requestRedeem` drips and moves `shares` from the caller to the vault. [NatSpec 721]
  2. It burns `fee = ceil(shares × redeemFeeRate / WAD)` at once. It queues `shares − fee` for the caller. [NatSpec 722] [README 57]
  3. The fee rate is fixed at request time. Later rate changes do not touch queued requests. [README 57]
  4. `pendingRedeemShares` rises by the queued amount. The vault holds the queued shares in escrow. [README 58]
  5. Redeem requests cannot be cancelled. No function removes them, except processing. [CODE: no such function] [SPARK_FINDINGS Appendix A, C12]
  6. Processing visits entries in order. It is limited by `maxShares`, `maxRequests` and `convertToShares(availableLiquidAssets())`, checked again before each request. [NatSpec 624-626]
  7. With zero liquidity, the call succeeds and fills nothing. [CODE 433]
  8. Each fill burns the escrowed shares. It converts their value at `nowChi` to savings shares, rounding down. It redeems those savings shares for the owner. [NatSpec 626-630]
  9. The owner receives at most the value of the burned shares. Rounding stays with the vault. [NatSpec 627-628] [CODE 443]
  10. Payout follows §5.5.
- **Value attribution over time:**
  - A queued redeemer stays a holder until her fill. Her escrowed shares earn `vsr` and absorb `impair`. [README 58]
  - She is paid at the `nowChi` of her fill, not of her request. [NatSpec 626-628]
  - Redeem fills can use pooled backing, including the backing of pending deposits and cancellations. [README 59, 69] [CODE 431]
- **Rounding:**
  - The fee rounds up, in favour of the vault. [NatSpec 722]
  - Burned shares to assets rounds down. Assets to savings shares rounds down. The savings redeem rounds down. [NatSpec 627-628] [A-11]
  - All three favour the vault. The redeemer loses at most T-3.

### 5.5 Payouts, fallback to claimable, `claim`

- **Entry points:** internal payout in both payout queues; `claim(owner)`.
- **Who:** `claim` is permissionless. It reverts if the caller or the owner is `FROZEN`. [NatSpec 734-736]
- **Effects:**
  1. If the owner is `REGISTERED`, the vault first tries a direct redeem to the owner. [README 63]
  2. If the owner is not `REGISTERED`, or the direct redeem reverts, the vault redeems to itself and credits `claimableAssetsOf[owner]` and `totalClaimable` with the assets received. [README 63] [CODE 986-992]
  3. A failing owner therefore cannot block the queue. [README 63]
  4. If the redeem to the vault also reverts, the whole `process*` call reverts. [README 65]
  5. `claim(owner)` sends all of `claimableAssetsOf[owner]` to the owner, never to another address. It zeroes the owner's claim and lowers `totalClaimable` by the same amount. [NatSpec 733-738]
  6. `claim` reverts if there is nothing to claim or the asset transfer fails. [NatSpec 735-736]
  7. There is no sweep. Claims of an owner who can never receive are recoverable only by upgrade. [NatSpec 737-738]
- **Value attribution over time:** a claim is a fixed asset amount, held as assets in the vault. It earns nothing and loses nothing. [CODE 989-992] [ASSUMPTION: no sweep or impair touches it]
- **Rounding:** none added by the vault. Strict.

### 5.6 Liquidity and `take`

- **Entry points:** `take(savingsShares)`; view `availableLiquidAssets`.
- **Who:** `TAKER_ROLE`, paused or not. [README 69, 82]
- **Effects:**
  1. `take` sends the stated savings shares to the caller. The amount is in savings shares, not assets. [NatSpec 544-550]
  2. `take` can use any savings shares the vault holds, including the backing of pending deposits and cancellations. [README 69, 130]
  3. `take` reverts above the vault's savings-share balance. [CODE 272-275]
  4. `take` changes no ledger, queue or `chi`. [CODE 271-280]
- **Value attribution over time:** taken capital is outside the scene. No on-chain record ties it to a claimant class. Losses on it reach holders only through `impair`. [README 36] [ASSUMPTION]
- **Rounding:** none.

### 5.7 Pause and unpause

- **Entry points:** `pause`, `unpause`.
- **Who:** `PAUSER_ROLE`, `UNPAUSER_ROLE`. [README 80]
- **Effects:**
  1. While paused, `requestDeposit`, `requestRedeem`, `processPendingDeposits` and `processPendingRedeems` revert. [README 81]
  2. While paused, these stay open: `requestDepositCancellation`, `processPendingDepositCancellations`, `claim`, `take`, `drip`, `setAccountStatus`, transfers and approvals. [README 82] [NatSpec 655-657]
  3. `impair` works only while paused. [README 83]
  4. Purpose: pausing first stops deposit and redeem requests and their processing, so that they cannot front-run the impairment. [README 36]
- **Value attribution over time:** while paused, nobody enters or leaves the holder set through the vault. The holders at pause time absorb the impairment. [README 36, 81] [ASSUMPTION for "holders at pause time"]
- **Rounding:** none.

### 5.8 Account status

- **Entry points:** `setAccountStatus`, `requestRegistration`.
- **Who:** `WARDEN_ROLE` for `setAccountStatus`, paused or not. Anyone for `requestRegistration`. [README 87]
- **Effects:**
  1. `setAccountStatus` sets any address except `address(0)` and the vault. Those two always stay `NONE`. [NatSpec 556-560]
  2. `requestRegistration` changes no state. [NatSpec 677]
  3. Status rules per function: see §2 and §8.
  4. A status change changes no balance, claim or request. [CODE 286-294]
- **Value attribution over time:** a `FROZEN` account keeps its balance and its claim value. Its balance cannot move. Its payouts become claimable but cannot be claimed while `FROZEN`. [NatSpec 28-32] [README 91]
- **Rounding:** none.

### 5.9 ERC-20 and `permit`

- **Entry points:** `transfer`, `transferFrom`, `approve`, two `permit` variants.
- **Who:** `transfer` and `transferFrom` need non-`FROZEN` sender, receiver and caller [README 7] [NatSpec 30]. `approve` and `permit` anyone.
- **Effects:**
  1. Transfers to `address(0)` or to the vault revert. [README 7]
  2. A transfer moves the exact amount and leaves `totalSupply` unchanged. [README 7] [ASSUMPTION: standard ERC-20]
  3. `transferFrom` by a spender uses the allowance. A maximum allowance is not decreased. [CODE 642-652] [ASSUMPTION: standard ERC-20]
  4. `permit` sets an allowance from an EIP-712 signature. It accepts ECDSA signatures for accounts without code and ERC-1271 signatures for accounts with code. [README 7] [NatSpec 748-751]
  5. A permit binds owner, spender, value, nonce, deadline, chain id and vault address. Each nonce works once. A permit past its deadline reverts. [CODE 97-99, 671-692] [ASSUMPTION: EIP-2612]
- **Value attribution over time:** not applicable.
- **Rounding:** none.

### 5.10 Admin configuration

- **Entry points:** `setMaxRedeemFeeRate`, `setRedeemFeeRate`, `setMinDeposit`, `setMinDepositCancellation`, `setMinRedeem`, `setVSRBounds`, `setVSR`, `setCapacity`.
- **Who:** see §2. Paused or not. [CODE 215-313, 464-467]
- **Effects:**
  1. Each setter checks its input as stated in §2 and writes one value. [README 110-117]
  2. `setVSRBounds` does not change or check the live `vsr`. [NatSpec 512-513]
  3. `setMaxRedeemFeeRate` does not change or check the live fee rate. [NatSpec 479-480]
  4. A new minimum applies only to later requests. [ASSUMPTION]
  5. `setCapacity` below `totalSupply` only stops deposit fills. It burns nothing. [NatSpec 573]
- **Value attribution over time:** a `vsr` change applies from the current block on, never back in time. [NatSpec 582]
- **Rounding:** none.

### 5.11 Initialization and upgrade

- **Entry points:** `initialize`, `upgradeToAndCall`.
- **Who:** `initialize` once, on the proxy only. The implementation cannot be initialized. [NatSpec 445] [CODE 166-168]. `upgradeToAndCall` only `DEFAULT_ADMIN_ROLE`. [CODE 208-209]
- **Effects:**
  1. `initialize` reads the asset and its decimals from the savings vault. [NatSpec 445]
  2. It sets `chi = vsr = minVSR = maxVSR = RAY` and `rho = now`. [NatSpec 446-447] [README 34]
  3. It grants `DEFAULT_ADMIN_ROLE` to the admin, sets the three nonzero minimums and approves the savings vault for the asset. [NatSpec 447-449]
  4. Storage-layout compatibility across upgrades is out of scope.
- **Value attribution over time / rounding:** not applicable.

## 6. Intended invariants

- **I-1** `totalSupply` equals the sum of all balances. [CODE 1023]
- **I-2** The vault's own balance equals `pendingRedeemShares`. [README 58]
- **I-3** `pendingDepositSavingsShares` equals the sum of unfilled shares of deposit entries at or after the head. [README 75] [NatSpec 896]
- **I-4** `pendingCancelledDepositSavingsShares` equals the same sum for the cancellation queue. [README 75] [NatSpec 898-903]
- **I-5** `pendingRedeemShares` equals the same sum for the redeem queue. [README 75] [NatSpec 905-906]
- **I-6** `totalClaimable` equals the sum of `claimableAssetsOf`. [README 75]
- **I-7** The vault's asset balance is at least `totalClaimable`. [README 63] [NatSpec 1080-1085] [ASSUMPTION for "at least"]
- **I-8** Each head counter is at most its queue length. Every entry before the head has zero shares. [README 74]
- **I-9** Head counters never decrease. [README 74] [ASSUMPTION]
- **I-10** A request's unfilled shares never increase after creation. [NatSpec 49-50] [ASSUMPTION]
- **I-11** A request's owner never changes while it has unfilled shares. A cancellation entry has the owner of its deposit request. [NatSpec 46-47, 697-699]
- **I-12** `RAY ≤ minVSR ≤ maxVSR ≤ MAX_VSR`. [NatSpec 512]
- **I-13** `vsr ≥ RAY`. Accrual never lowers `chi`. [NatSpec 851-853] [CODE 241, 307]
- **I-14** `redeemFeeRate ≤ MAX_REDEEM_FEE` and `maxRedeemFeeRate ≤ MAX_REDEEM_FEE`. [NatSpec 479] [CODE 216, 465]
- **I-15** `minDeposit`, `minDepositCancellation` and `minRedeem` are nonzero. [NatSpec 449, 487, 495, 503]
- **I-16** `maxCapacity ≤ type(uint128).max`. [NatSpec 574]
- **I-17** `address(0)` and the vault have status `NONE`. [NatSpec 559]
- **I-18** `chi` changes only through accrual (up) and `impair` (down). [NatSpec 851-855] [README 126]
- **I-19** A `FROZEN` account's balance does not change. Its claim does not decrease. [NatSpec 28-32]
- **I-20** Shares are minted only to `REGISTERED` owners. [NatSpec 24-27]
- **I-21** Direct asset payouts go only to `REGISTERED` owners. [NatSpec 22-23, 611-612]
- **I-22** A deposit fill never pushes `totalSupply` above `maxCapacity`. [NatSpec 573]
- **I-23** An account's balance falls only by its own action, or by a spender's action within the allowance it granted. [README 7] [ASSUMPTION: standard ERC-20]
- **I-24** While paused, `totalSupply` does not change. [README 36, 81]
- **I-25** `setVSR` does not change `nowChi` in the block of the call. [NatSpec 582]
- **I-26** A redeem fill pays at most the value, at `nowChi`, of the shares it burns. [NatSpec 627-628]
- **I-27** A deposit fill mints shares worth, at `nowChi`, at most the asset value of the savings shares it consumes. [CODE 355-356] [NatSpec 1098]
- **I-28** The proceeds of a request go only to its owner, directly or as a claim. [NatSpec 46-47, 732-738]

## 7. Accepted tolerances

These are the only tolerances a property may use.

- **T-1 Conversions.** `convertToAssets` and `convertToShares` return the exact value rounded down. The result is below the exact value by less than one unit. [NatSpec 1089, 1098]
- **T-2 Deposit fill.** Let `a` be `savings.convertToAssets` of the savings shares consumed. The shares minted are worth at most `a` at `nowChi`. They are worth at least `a` minus `nowChi / RAY` (rounded up) minus one asset unit. [CODE 355-356] [NatSpec 1098]
- **T-3 Redeem fill.** The assets paid are at most `convertToAssets` of the burned shares. They are below it by less than the asset value of one savings share (rounded up) plus one asset unit. [NatSpec 626-628] [README 59] [CODE 443-445] [A-11]
- **T-4 Redeem fee.** The fee is the exact fee `shares × redeemFeeRate / WAD` rounded up. It exceeds the exact fee by less than one share. [NatSpec 722] [README 57]
- **T-5 Impairment.** After `impair(L)`, `totalAssets()` is at most the old `totalAssets()` minus `L`. It is at least that minus `totalSupply / RAY` (rounded up) minus one asset unit. [NatSpec 527-528] (README 36 says "decremented by `assets_`" with no tolerance; see Q-2.)
- **T-6 Accrual.** No source gives a rounding bound for accrual. Strict, no tolerance. No property may compare split accrual with single accrual.
- **T-7 Capacity.** Strict, no tolerance on overshoot: deposit fills never push `totalSupply` above `maxCapacity`. [NatSpec 573]
- **T-8 Cancellation payout.** Strict, no tolerance: the owner receives, directly or as a claim, exactly what the savings vault pays for the cancelled savings shares. [README 52] [CODE 401, 974-995]
- **T-9 Claim.** Strict, no tolerance: `claim` pays exactly the recorded claim. [NatSpec 733]
- **T-10 Split comparisons.** Strict, no tolerance: no source lets a split of one fill or one request into parts pay, mint or save more in total than the whole.
- **T-11 Savings vault.** The savings vault's executed amounts are below its `convert*` results by at most one unit. [README 18] [ASSUMPTION for "one unit"]

## 8. Lifecycle matrix

"OK" = allowed if the other preconditions hold. "R" = reverts. "S" = status column is the caller's. "O" = status column is the request owner's. "—" = status has no effect.

| Function | Col. | Not paused: NONE | REG | FROZEN | Paused: NONE | REG | FROZEN | Source |
|---|---|---|---|---|---|---|---|---|
| `requestDeposit` | S | R | OK | R | R | R | R | [NatSpec 685] |
| `requestRedeem` | S | R | OK | R | R | R | R | [NatSpec 719] |
| `requestDepositCancellation` by owner | O | R | OK | R | R | OK | R | [NatSpec 700-702] |
| `requestDepositCancellation` by operator | O | OK | OK | OK | OK | OK | OK | [NatSpec 700-702] |
| `processPendingDeposits` (visited non-cancelled entry) | O | R | OK | R | R | R | R | [NatSpec 592, 596] |
| `processPendingDepositCancellations` | O | OK, claim | OK, direct or claim | OK, claim | OK, claim | OK, direct or claim | OK, claim | [NatSpec 608-612] |
| `processPendingRedeems` | O | OK, claim | OK, direct or claim | OK, claim | R | R | R | [NatSpec 623, 629-630] |
| `claim` (caller and owner) | S and O | OK | OK | R | OK | OK | R | [NatSpec 734-736] |
| `transfer` (sender and receiver) | S and receiver | OK | OK | R | OK | OK | R | [README 7, 82] |
| `transferFrom` (caller, from, to) | all three | OK | OK | R | OK | OK | R | [README 7, 82] |
| `approve`, `permit` | — | OK | OK | OK | OK | OK | OK | [README 136] |
| `requestRegistration`, `drip` | — | OK | OK | OK | OK | OK | OK | [NatSpec 676] [README 82] |
| `impair` (role) | — | R | R | R | OK | OK | OK | [NatSpec 526] |
| `take`, `setAccountStatus` (role) | — | OK | OK | OK | OK | OK | OK | [README 82] |
| `setCapacity`, `setVSR`, `setRedeemFeeRate`, admin setters, `pause`, `unpause`, `upgradeToAndCall` (role) | — | OK | OK | OK | OK | OK | OK | [CODE 215-313, 464-485] |

Row group: state `chi == 0` after a full impairment. Other preconditions as above.

| Function | Behaviour at `chi == 0` | Source |
|---|---|---|
| `convertToShares` | Reverts | [NatSpec 530-532] |
| `convertToAssets`, `totalAssets`, `assetsOf` | Return zero | [CODE 914-916, 944-946] |
| `drip`, `setVSR` | OK. `chi` stays zero | [CODE 723] |
| `processPendingDeposits` | Does not revert at a `REGISTERED` head. Mints nothing, because the capacity in savings shares is zero. Still skips cancelled entries. Still reverts at a non-`REGISTERED` head | [CODE 326-329, 341, 347, 350]; NatSpec says it reverts (Q-3) |
| `processPendingRedeems` | Reverts once it reaches a fill step. Succeeds as a no-op with an empty queue, zero `maxShares` or zero `maxRequests` | [CODE 428-431] |
| `requestDeposit`, `requestRedeem` | OK when not paused. No conversion is used | [CODE 495-518, 561-588] |
| `requestDepositCancellation`, `processPendingDepositCancellations` | OK. Neither uses `convertToShares` | [CODE 374-411, 520-559] |
| `claim`, `transfer`, `transferFrom`, `approve`, `permit` | OK | [CODE 594-710] |
| `impair` | Reverts: `totalAssets()` is zero, so no nonzero amount fits | [CODE 254, 258-260] |

Also: with `totalSupply == 0`, `impair` reverts. [NatSpec 529-530]

## 9. Documented design choices

- **D-1** `setVSRBounds` does not re-check the live `vsr`. The live `vsr` can sit outside new bounds. [NatSpec 512-513]
- **D-2** `setMaxRedeemFeeRate` does not re-check the live fee. The live fee can exceed the new cap. [NatSpec 479-480]
- **D-3** `NONE` accounts can hold, send and receive spPRIME, and claim. [NatSpec 19-23] [README 89, 135]
- **D-4** A non-`REGISTERED`, non-cancelled entry that processing visits makes `processPendingDeposits` revert until the operator cancels it. [NatSpec 596-597] [README 45]
- **D-5** A balance below `minRedeem` cannot be redeemed. The minimum is checked before the fee. [NatSpec 720] [README 56]
- **D-6** Pending deposit and cancellation backing is pooled. `take` and redeem fills can use it. `availableLiquidAssets()` includes it. [README 5, 59, 69, 130] [CODE 910-912]
- **D-7** Redeem requests cannot be cancelled. [CODE: no function] [SPARK_FINDINGS Appendix A, C12]
- **D-8** `chi` can fall through `impair`. A full impairment makes `convertToShares` revert. Only an upgrade undoes it. [NatSpec 530-536] [README 36]
- **D-9** There is no sweep of stray assets or of claims that can never be paid. [NatSpec 737-738]
- **D-10** `impair` writes down only holders, including queued redeemers. It does not write down pending deposit or cancellation claims or claimables. [CODE 252-265] [README 36, 58]
- **D-11** Gains are not booked. Holders earn only `vsr`. Savings yield on holder backing above `vsr` stays in the pool. [README 36]
- **D-12** Cancellations stay open while paused. `requestDepositCancellation` does not drip. [NatSpec 700, 705] [README 32, 82]
- **D-13** The operator can cancel any pending deposit, for any owner status. [NatSpec 700-702]
- **D-14** The fee is burned at request time. Its rate is fixed then. [README 57] [NatSpec 722]
- **D-15** Fully cancelled entries stay in the deposit queue with zero shares until processing skips them. [NatSpec 705-707] [README 51]
- **D-16** `claim` is permissionless and always pays the owner. [NatSpec 733-738]
- **D-17** Redeem processing with zero liquidity succeeds and fills nothing. [CODE 433] [NatSpec 624-625]
- **D-18** `FROZEN` claims remain in the vault and cannot be claimed while `FROZEN`. [README 91]

## 10. Open questions and documentation conflicts

- **Q-1 `vsr` bounds.** README 35: "`vsr` must stay within `[minVSR, maxVSR]`." NatSpec 512-513: the live `vsr` is not changed even if it falls outside new bounds. The code follows the NatSpec [CODE 236-246]. NatSpec wins (D-1).
- **Q-2 Impairment exactness.** README 36: `impair` rewrites `chi` "so that `totalAssets` is decremented by `assets_`". NatSpec 527-528 gives an integer formula, which floors twice. The code follows the NatSpec [CODE 258-262]. T-5 states the bound.
- **Q-3 Processing at `chi == 0`.** NatSpec 530-532 and README 36 say deposit and redeem processing revert after a full impairment. The code reverts redeem processing at its first fill step. Deposit processing does not revert at a `REGISTERED` head; it mints nothing [CODE 326-329, 350].
- **Q-4 Queued deposits.** README 43: queued depositors earn yield "since the vault holds their savings shares". README 5, 59 and 69: that backing is pooled and `take` can move it. The code pools it [CODE 271-280, 431, 910-912]. Which statement is the intent for a depositor's claim when the pool is short?
- **Q-5 Depositor exit.** README 82: cancellations stay open "so unfrozen depositors can always exit". README 89 and NatSpec 700-702: `NONE` owners cannot self-cancel, and every exit needs `OPERATOR_ROLE` processing. The code follows README 89 [CODE 536-539].
- **Q-6 `chi()` meaning.** NatSpec 850: `chi()` "Returns the current rate accumulator value". The code returns the value at `rho`; `nowChi()` is current [CODE 123, 926-931].
- **Q-7 Standard ERC-20.** README 7: "a standard ERC-20". The code runs `_transfer` before the allowance check [CODE 640-652]. A zero-amount `transferFrom` by any caller, from any non-`FROZEN` address including `address(0)`, succeeds with no allowance. No intent source states whether that is wanted.
- **Q-8 Pause and front-running.** README 36: pausing first stops requests and processing "so they cannot front-run the impairment". No source says who absorbs a loss that happened off-chain before the pause, when processing ran between the loss and the pause.
- **Q-9 Loss larger than holder value.** No source says who absorbs a loss on taken capital that exceeds `totalAssets()`, or that hits backing owed to pending deposits and cancellations (D-6, D-10).
- **Q-10 Zero-share deposit request.** No source says what happens when the savings vault mints zero shares for a dust deposit. The code queues a zero-share entry, which processing skips as cancelled and which cannot be cancelled [CODE 341, 531].
