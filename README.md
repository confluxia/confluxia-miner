# Confluxia miner

Python 3.11+ CLI for the Confluxia pools on Bittensor EVM testnet, chain 945. It uses the Bittensor SDK's native wallet and encrypted EVM keystore. Node.js 22.13+ runs the bundled local proof helper; Node 24 LTS is recommended. No npm install is needed to run it.

## Install

From the miner directory, with Python and Node on PATH:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
confluxia --help
```

To install a prebuilt wheel, run `python -m pip install confluxia_miner-*.whl` in the same environment. The wheel includes the circuit, the public proving key and the helper.

## Wallet setup

By default the CLI uses wallet `miner`, hotkey `default`, and the separately encrypted EVM key `default` under `~/.bittensor/wallets`. Select other keys with `--wallet`, `--hotkey`, `--evm-key` and `--wallet-path`. To avoid repeating them, see [Settings](#settings). Existing miners can use their own sr25519 hotkey. None of these commands needs a coldkey.

Check existing EVM keys with `btcli evm key list --wallet miner`. Only if needed, create a hotkey with `btcli wallet new-hotkey -w miner -H default` and an EVM key with `btcli evm key new --wallet miner --name default`. Back up keys securely. Fund the EVM address with **testnet** TAO for the deposit plus gas. The withdrawal signer also needs gas. See [Bittensor wallets](https://www.bittensor.com/docs/concepts/wallets) and [Bittensor EVM](https://www.bittensor.com/docs/guides/evm).

## Commands

```sh
confluxia link --wallet miner --hotkey default --evm 0xYOUR_ADDRESS
confluxia deposit --pool 1 --out prove.txt
confluxia withdraw --pool 1 --note prove.txt
confluxia leaderboard
confluxia status --wallet miner --hotkey default
```

- **Link** needs two signatures: the hotkey's and the EVM wallet's. If the EVM key is in the wallet's Bittensor keystore, the CLI finds it by its address and signs, so no browser step is needed. Otherwise the CLI prints a link to the web app's signing page. Open it with the wallet that holds the key (for example MetaMask), click Sign and paste the signature back into the terminal. The private key never leaves that wallet. A link is stored by the Confluxia backend only. It does not change native chain address mappings, and linking a non-default EVM key does not change which key sends transactions. Select that one with `--evm-key NAME`.
- **Pools** hold 1, 10, 100 and 1000 TAO. The 0.1 TAO pool is retired: it takes no new deposits, but `withdraw --pool 0.1` still works for an existing note. The CLI confirms the chain and pool denomination and asks before sending. `--yes` skips the question.
- **Deposit** writes the note to a new file with mode 0600 before it sends the transaction, and never overwrites a file. Without `--out` it picks a random filename in the working directory. Anyone with the note can withdraw, so keep it private and backed up. A note file alone does not prove that the deposit went through. Check the transaction hash before retrying an interrupted deposit.
- **Withdraw** works once the deposit is finalized and indexed. The CLI accepts the same notes as the web app. Pass a file, or omit `--note` to type it at a hidden prompt: a note on the command line can show up in shell history and process listings. The helper computes the commitment, the tree path and the proof locally, and checks the root before proving. The withdrawal goes to the signing EVM address unless you pass `--recipient 0x...`. A protocol fee may be deducted. The CLI never sends a note to the API.
- **Leaderboard** ranks linked miners by volume over the last 24 hours. `--limit 50` shows more rows. It shows full SS58 hotkeys and aggregate volume, and needs no wallet.
- **Status** lists the miner's linked addresses and their gross deposit and withdrawal volume. The hotkey signs the request.

## Rewards

Validators pay miners through weights, once per epoch (360 blocks on SN727). See [docs/rewards.md](https://github.com/confluxia/confluxia-mono/blob/main/docs/rewards.md) for the full rules.

For each epoch your hotkey gets a score, added up over all wallets you linked:

- **Gas:** the gas your wallets spent on deposits and withdrawals sent straight to a pool, at 100%.
- **Fees:** the protocol fee of every withdrawal paid to one of your wallets, times a rate from 100% to 200% (150% by default, set by the admin). Bigger pools pay bigger fees.
- **Relaying:** 120% of the gas of the relays your operator finalized, times `min(1, stake value / 100 TAO)`.

**Your score is not what you are paid.** All miners share the protocol fees that every user paid in the epoch, in proportion to their scores, and never more than the subnet's miner emission. You can therefore be paid more or less than your gas. The subnet owner takes the rest of the emission, which Bittensor burns or recycles. You are paid in alpha, to your hotkey.

You see your score for the epoch in progress and for the last finished epoch on the Miner tab of the web app's account page.

**Validators can see your linked wallets.** To calculate rewards, the API shows validators which EVM wallets belong to which hotkey. It shows this to no one else.

## Relayer positions

Miners earn traffic rewards without any extra step. Relaying is a separate opt-in for the whole hotkey: run `confluxia enable-relayer`, stake, then run the [relayer](https://github.com/confluxia/confluxia-relayer/blob/main/README.md). Miners are only assigned withdrawals while the admin has relaying in public mode. `confluxia disable-relayer` stops new assignments.

See the [relay guide](https://github.com/confluxia/confluxia-mono/blob/main/docs/relay-testnet.md) for staking. `confluxia collateral --evm 0xYOUR_ADDRESS` shows prices, stake and capacity. `confluxia request-exit` starts the exit delay. Run it again if an admin shortened the delay. After the delay, leave in one of these ways. Each one burns the whole position.

- `confluxia exit` returns the alpha. It fails while alpha is missing, so nothing is lost by trying.
- `confluxia redeem --min-tao AMOUNT` pays the position's TAO after the subnet was dissolved. `confluxia collateral` shows the amount.
- `confluxia exit --min-alpha-rao AMOUNT` accepts less alpha after a real loss. Do not use it after a hotkey swap: wait until the manager follows the swap, then use a plain `exit`.

Update the CLI whenever new pools or a new manager are deployed. The addresses are part of the package.

## Settings

Read from the environment, or from `.env` in the directory where you run `confluxia`. See [.env.example](.env.example). An option on the command line wins over a setting.

| Setting | Default | Purpose |
|---|---|---|
| `CONFLUXIA_WALLET` | `miner` | Wallet (coldkey) name, the default of `--wallet` |
| `CONFLUXIA_HOTKEY` | `default` | Hotkey name, the default of `--hotkey` |
| `CONFLUXIA_WALLET_PATH` | `~/.bittensor/wallets` | The default of `--wallet-path` |
| `CONFLUXIA_CHAIN_ID` | `945` | `945` is testnet, `964` is mainnet |
| `CONFLUXIA_NETUID` | `727` | The subnet |
| `CONFLUXIA_API_URL` | `https://app.confluxia.io` | The Confluxia backend and web app. Signed messages name it, so it must match the backend's `AUTH_AUDIENCE`. |
| `CONFLUXIA_RPC_URL` | `CONFLUXIA_API_URL` + `/rpc` | The EVM JSON-RPC endpoint for transactions |

Use names only for the wallet and hotkey, never keys or paths. The EVM key has no setting; select it with `--evm-key`. The pool and manager addresses in the package are testnet's and must be changed before the CLI can be used on mainnet.

## Development

Run `python -m unittest discover -s tests -v` for the offline tests. `PYTHONPATH=. python tests/verify_proof.py` builds an artificial tree and checks a synthetic proof with a read-only call to the testnet verifier. It sends no transaction.

To regenerate the packaged proof helper, install the sibling frontend's locked dependencies with Yarn 4 and its supported Node version, then run `node build-prover.mjs ../../apps/frontend` here. The script checks the frontend's ceremony manifest and reuses the patched snarkjs and websnark libraries. Rebuild the wheel with `python -m pip wheel --no-deps . -w dist`.
