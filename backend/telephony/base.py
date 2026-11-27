"""Shared call representation and the target provider contract.

Step 2 implements the inbound portion only. Outbound/transfer/end operations are
declared here for the later provider integrations, not exposed as working APIs.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class InboundCall:
    call_id: str
    from_number: str
    to_number: str


class TelephonyProvider(Protocol):
    def receive_inbound_call(self, call: InboundCall) -> str: ...

    async def make_outbound_call(self, target_number: str) -> str: ...

    async def transfer_call(self, call_id: str, target_number: str) -> None: ...

    async def end_call(self, call_id: str) -> None: ...
