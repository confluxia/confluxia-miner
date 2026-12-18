import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID

from eth_account.messages import encode_defunct

ORIGIN = "https://app.confluxia.io"
NETWORKS = {945: "test", 964: "finney"}


def raw_setting(name):
    """Read NAME from the environment, then from .env in the current directory."""
    value = os.environ.get(name, "").strip()
    if not value and Path(".env").is_file():
        for line in Path(".env").read_text().splitlines():
            key, _, found = line.partition("=")
            if key.strip() == name:
                value = found.split("#")[0].strip()
    return value


def key_name_setting(name, default):
    """A wallet or key name from the environment or .env. Used as the default of the matching option."""
    value = raw_setting(name)
    if not value:
        return default
    if not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", value):
        raise SystemExit(f"Error: {name} must be a wallet or key name, not a path.")
    return value


def setting(name, default, maximum):
    value = raw_setting(name)
    if not value:
        return default
    if not value.isascii() or not value.isdigit() or not 0 < int(value) <= maximum:
        raise SystemExit(f"Error: {name} must be a whole number from 1 to {maximum}.")
    return int(value)


CHAIN = setting("CONFLUXIA_CHAIN_ID", 945, 2**63 - 1)
NETUID = setting("CONFLUXIA_NETUID", 727, 2**16 - 1)
if CHAIN not in NETWORKS:
    raise SystemExit("Error: CONFLUXIA_CHAIN_ID must be 945 (testnet) or 964 (mainnet).")
NETWORK = NETWORKS[CHAIN]
# Defaults for --wallet (the coldkey wallet name) and --hotkey. The options still override them.
WALLET = key_name_setting("CONFLUXIA_WALLET", "miner")
HOTKEY = key_name_setting("CONFLUXIA_HOTKEY", "default")
WALLET_PATH = raw_setting("CONFLUXIA_WALLET_PATH") or "~/.bittensor/wallets"


class Error(Exception):
    pass


def api(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = Request(ORIGIN + "/api/v1/" + path, data=data,
                      headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        if exc.code == 409 and path == "miner/addresses":
            raise Error("That EVM address is already linked to another hotkey.") from None
        if exc.code == 403 and path == "auth/challenge":
            raise Error("Not allowed.") from None
        if exc.code == 403 and path == "relay/poll":
            raise Error("Not allowed to relay. Run `confluxia enable-relayer`, and link this EVM address first.") from None
        raise Error(f"API request failed (HTTP {exc.code}).") from None


def authenticate(key, account=None, *, action=None):
    purpose = action or ("attach_address" if account else "list_addresses")
    address = account.address.lower() if account else None
    body = {"hotkey": key.ss58_address, "purpose": purpose}
    if account:
        body["evm_address"] = address
    challenge = api("auth/challenge", body)
    nonce = str(UUID(challenge["challenge_id"]))
    expires = int(datetime.fromisoformat(challenge["expires_at"]).timestamp())
    expected = "\n".join((
        "Confluxia authentication v1", f"Audience: {ORIGIN}", f"Chain ID: {CHAIN}",
        f"Action: {purpose}", f"Hotkey: {key.ss58_address}", f"EVM address: {address or '-'}",
        f"Nonce: {nonce}", f"Expires at: {expires}",
    ))
    if challenge["message"] != expected or not time.time() < expires <= time.time() + 330:
        raise Error("Unexpected or expired authentication challenge. Check the system clock.")
    message = expected.encode()
    signature = key.sign(message)
    if len(signature) != 64:
        raise Error("This backend requires an sr25519 hotkey.")
    proof = {"challenge_id": nonce, "hotkey_signature": "0x" + bytes(signature).hex()}
    if account:
        signed = account.sign_message(encode_defunct(primitive=message))
        proof["evm_signature"] = "0x" + bytes(signed.signature).hex()
        return api("relay/poll" if action == "relay_poll" else "miner/addresses", proof)
    if action in ("enable_relayer", "disable_relayer"):
        return api("miner/relayer/" + action.split("_")[0], proof)
    return api("miner/addresses/query", proof)

