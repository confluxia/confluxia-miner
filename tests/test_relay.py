import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from eth_utils import keccak
from confluxia_cli import parser
from confluxia_cli.api import CHAIN, NETUID, Error
from confluxia_cli.relay import execute, validate, verify, WITHDRAW
from confluxia_cli.pools import POOLS, calldata


class TestRelay(unittest.TestCase):
    def test_assignment(self):
        manager, op, recipient = ['0x'+c*40 for c in '123']
        fee = 5*10**13
        job = dict(id='123', manager=manager, pool=POOLS['0.1'].lower(), recipient=recipient,
                   nullifier='0x'+'ab'*32, fee=str(fee), deadline=int(time.time())+60)
        data = calldata(WITHDRAW,bytes(256),bytes(32),bytes.fromhex(job['nullifier'][2:]),recipient,op,fee,0)
        job['digest'] = keccak(hexstr=data).hex()
        validate(job,manager,op)
        verify(job,op,data)
        with self.assertRaises(Error):
            verify({**job,'recipient':op},op,data)
        with self.assertRaises(Error):
            validate({**job,'fee':'0'},manager,op)

    @patch('confluxia_cli.relay.bt.evm')
    def test_position_commands(self, evm):
        manager = '0x' + '1' * 40
        rpc = evm.EvmRpc.return_value
        rpc.chain_id.return_value, rpc.call.return_value = CHAIN, hex(NETUID)
        evm.prepare_transaction.return_value = SimpleNamespace(gas=1, gas_price_wei=1, chain_id=CHAIN)
        evm.send_transaction.return_value = dict(tx_hash='0x', success=True)
        for command, expected in (
            (['request-exit'], calldata('requestExit()')),
            (['exit'], calldata('exit()')),
            (['exit', '--min-alpha-rao', '5'], calldata('exitWithMinimum(uint256)', 5)),
            (['redeem', '--min-tao', '1.5'], calldata('redeemTao(uint256)', 15 * 10**17)),
        ):
            execute(parser().parse_args([*command, '--yes', '--manager', manager]), SimpleNamespace(address=manager))
            self.assertEqual(evm.prepare_transaction.call_args.kwargs['data'], expected)
        with self.assertRaises(Error):
            execute(parser().parse_args(['exit', '--min-alpha-rao', '0', '--yes', '--manager', manager]),
                    SimpleNamespace(address=manager))
