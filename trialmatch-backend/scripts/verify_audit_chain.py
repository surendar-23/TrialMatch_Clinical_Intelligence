"""CLI script to verify the audit_events hash chain — Step 4.

Usage (after Step 4 is implemented):
    python scripts/verify_audit_chain.py

Calls app.services.audit.verifier.verify_chain() outside FastAPI context and
prints a pass/fail report suitable for regulatory inspection.
"""
