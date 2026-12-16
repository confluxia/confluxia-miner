import time
import unittest

from eth_utils import keccak
from confluxia_cli.api import Error
from confluxia_cli.relay import validate, verify, WITHDRAW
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
