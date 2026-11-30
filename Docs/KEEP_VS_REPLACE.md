# Keep versus replace

Keep the existing React UI, route names, visual design, API payloads, agent persona,
knowledge/memory, archive files, existing database and credentials. No redesign is requested.

Add a native SQLite foundation for new installs while preserving the PostgreSQL path for
existing users. Extend the API through compatible adapters. Add Pipecat/LiveKit media separately
from the RingCentral REST archive integration; RingCentral is not the SIP carrier.

Retire optional legacy bootstrap and Docker artifacts only after the parity gate and an actual
backup. Do not delete the current user's uncommitted work. Published history stays intact.
