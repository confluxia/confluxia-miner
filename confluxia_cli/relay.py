"""Relayer commands."""
import time

import bittensor as bt
from eth_abi import decode
from eth_account.messages import encode_defunct
from eth_utils import keccak, to_checksum_address

from .api import CHAIN, NETUID, ORIGIN, Error, api, authenticate
from .pools import POOLS, calldata, tao

WITHDRAW = 'withdraw(bytes,bytes32,bytes32,address,address,uint256,uint256)'


def validate(job, manager, operator):
    pools = {addr.lower(): 10**17 * 10**i for i, addr in enumerate(POOLS.values())}
    if (job['manager'] != manager.lower() or job['pool'] not in pools
            or int(job['fee']) != pools[job['pool']] * 5 // 10000
            or not time.time() + 10 < job['deadline'] <= time.time() + 125):
        raise Error('Invalid assignment.')
    fields = ('Confluxia relay v1', str(CHAIN), job['manager'], job['id'], job['pool'],
              job['nullifier'], job['recipient'], operator.lower(), job['fee'],
              str(job['deadline']), job['digest'])
    if any('|' in x for x in fields):
        raise Error('Invalid assignment field.')
    return encode_defunct(text='|'.join(fields))


def verify(job, operator, data):
    raw = bytes.fromhex(data[2:])
    if keccak(raw).hex() != job['digest']:
        raise Error('Proof digest mismatch.')
    proof, root, n, recipient, relayer, fee, refund = decode(WITHDRAW[9:-1].split(','), raw[4:])
    expected = calldata(WITHDRAW, proof, root, bytes.fromhex(job['nullifier'][2:]),
                        job['recipient'], operator, int(job['fee']), 0)
    if expected != data or len(proof) != 256 or job['deadline'] <= time.time():
        raise Error('Unexpected or expired withdrawal.')


def execute(args, account):
    if args.command == 'relay':
        wallet = bt.Wallet(name=args.wallet, hotkey=args.hotkey, path=args.wallet_path)
    manager = to_checksum_address(args.manager)
    rpc = bt.evm.EvmRpc(ORIGIN + '/rpc')
    if rpc.chain_id() != CHAIN or int(rpc.call('eth_call', [
            {'to': manager, 'data': calldata('NETUID()')}, 'latest']), 16) != NETUID:
        raise Error('Wrong chain or manager subnet.')

    def send(target, data, limit=None):
        preview = bt.evm.prepare_transaction(rpc, account.address, target, value_wei=0, data=data)
        cost = preview.gas * preview.gas_price_wei
        if preview.chain_id != CHAIN or (limit is not None and cost > limit):
            raise Error(f'Wrong chain, or estimated gas of {tao(cost)} TAO is above --max-gas-tao.')
        print(f'{args.command} to {target} · estimated gas {tao(cost)} TAO')
        if not args.yes and input('Submit? [y/N] ').lower() not in ('y', 'yes'):
            raise Error('Cancelled.')
        result = bt.evm.send_transaction(rpc, account, preview, wait=True)
        print(result['tx_hash'], flush=True)
        if not result["success"]:
            raise Error('Transaction reverted.')

    if args.command == "collateral":
        return collateral(rpc, manager, to_checksum_address(args.evm))
    if args.command == 'stake':
        if not 0 < args.alpha_rao < 2**64 or not 0 < args.min_shares < 2**256:
            raise Error('Check raw alpha and minimum share amounts.')
        print(f'Approve {args.alpha_rao} alpha rao for {manager}')
        send('0x'+'805'.zfill(40), calldata('approve(address,uint256,uint256)', manager, NETUID, args.alpha_rao))
        send(manager, calldata('stake(uint64,uint256)', args.alpha_rao, args.min_shares))
    elif args.command == 'exit' and args.min_alpha_rao is not None:
        if not 0 < args.min_alpha_rao < 2**64:
            raise Error('Check the minimum amount of raw alpha.')
        print('This burns the whole position. If the validator hotkey was only swapped, wait for followDelegateSwap instead.')
        send(manager, calldata('exitWithMinimum(uint256)', args.min_alpha_rao))
    elif args.command == 'redeem':
        print('This burns the whole position, including its claim on any alpha.')
        send(manager, calldata('redeemTao(uint256)', int(args.min_tao * 10**18)))
    elif args.command != 'relay':
        send(manager, calldata('exit()' if args.command == 'exit' else 'requestExit()'))
    else:
        while True:
            if not api('relay').get('open', True):
                if not args.loop:
                    raise Error('Relaying is switched off by the admin.')
                print('Relaying is switched off by the admin. Waiting.', flush=True)
                time.sleep(30)
                continue
            job = authenticate(wallet.hotkey, account, action='relay_poll')
            if job:
                signed = account.sign_message(validate(job, manager, account.address))
                data = api('relay/accept', dict(id=job['id'], recipient=job['recipient'],
                           signature='0x'+bytes(signed.signature).hex()))['calldata']
                verify(job, account.address, data)
                print(f"Relay fee {tao(job['fee'])} TAO. Subnet rewards reimburse gas in proportion to your stake.")
                send(to_checksum_address(job['pool']), data, int(args.max_gas_tao * 10**18))
            if not args.loop:
                return
            time.sleep(5)


def collateral(rpc, manager, operator):
    block = rpc.call('eth_getBlockByNumber', ['finalized', False])['number']

    def read(target, method, *args):
        return int(rpc.call('eth_call', [{'to': target, 'data': calldata(method, *args)}, block]), 16)

    prices = '0x'+'808'.zfill(40)
    print(f'SN{NETUID} at finalized block', int(block, 16))
    for method in ('getAlphaPrice', 'getMovingAlphaPrice'):
        value = read(prices, method+'(uint16)', NETUID)
        print(method, tao(value), 'TAO per alpha', '' if value else '· assignments blocked')
    print('Alpha rao', read(manager, 'alpha(address)', operator))
    print('New exit delay in seconds', read(manager, 'exitDelay()'))
    print('Exit timestamp', read(manager, 'unlockAt(address)', operator))
    print('Frozen', bool(read(manager, 'frozen(address)', operator)))
    claimable = read(manager, 'claimableTao(address)', operator)
    print('Redeemable after a dissolution', tao(claimable - claimable % 10**9), 'TAO')
    if read(manager, 'windingDown()'):
        print('Staking is closed for good. Request an exit, then use `confluxia redeem`.')
    print('Gross capacity', tao(read(manager, 'capacity(address)', operator)), 'TAO before reservations')
