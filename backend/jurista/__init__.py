"""Jurista research backend — all core logic lives in this service.

Binding rule 1: the Next.js app is a thin shell (session/auth/proxy only);
every research capability — retrieval, generation, citation gating — belongs
here, so one code base serves all three editions (E1/E2/E3).
"""

__version__ = "0.1.0"
