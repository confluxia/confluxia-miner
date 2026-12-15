import json
import time
from datetime import datetime
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID

from eth_account.messages import encode_defunct

ORIGIN = "https://app.confluxia.io"
CHAIN = 945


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
        if exc.code == 409:
            raise Error("That EVM address is already linked to another hotkey.") from None
        raise Error(f"API request failed (HTTP {exc.code}).") from None


def authenticate(key, account=None):
    purpose = "attach_address" if account else "list_addresses"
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
        return api("miner/addresses", proof)
    return api("miner/addresses/query", proof)
