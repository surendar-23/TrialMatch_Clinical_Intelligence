"""claude_client.py — Criterion parser backed by the local Claude Code CLI.

Instead of calling the Anthropic API with a key, this module invokes
``claude --print`` as an async subprocess.  The full prompt is written to
stdin and Claude's text response is read from stdout.  No ``ANTHROPIC_API_KEY``
is required — authentication is handled by the Claude Code installation
already present on this machine.

Usage::

    client = ClaudeClient()
    result = await client.parse_criterion(
        db=session,
        criterion_text="Age 18 or older",
        trial_version_id=1,
        model_version_id=1,
    )
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["ClaudeClient"]

logger = structlog.get_logger(__name__)

_PROMPTS_DIR = Path(__file__).parent / "prompts"

# Matches a JSON object inside a fenced code block (```json ... ```) or bare.
_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)

# Seconds to wait for Claude CLI before giving up on a single criterion.
_CLI_TIMEOUT_SECONDS = 120


def _resolve_claude_argv() -> list[str]:
    """Return the argv prefix needed to invoke the claude CLI on this OS.

    On Windows, npm installs wrap Node scripts in .cmd shim files that
    require ``cmd /c`` to be interpreted by CreateProcess.  On POSIX,
    ``claude`` is a plain executable.

    Returns:
        A list like ``["cmd", "/c", "C:\\...\\claude.cmd", "--print"]``
        or ``["claude", "--print"]``.

    Raises:
        FileNotFoundError: If no claude CLI can be located on PATH.
    """
    if sys.platform == "win32":
        for name in ("claude.cmd", "claude"):
            path = shutil.which(name)
            if path:
                return ["cmd", "/c", path, "--print"]
    else:
        path = shutil.which("claude")
        if path:
            return [path, "--print"]

    raise FileNotFoundError(
        "claude CLI not found on PATH. "
        "Install Claude Code from https://claude.ai/code "
        "and ensure it is on your system PATH."
    )


# Resolved once at import time so every call uses the same argv.
_CLAUDE_ARGV = _resolve_claude_argv()


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _compute_input_hash(criterion_text: str, prompt_template_version: str) -> str:
    """Return SHA-256 hex digest of the cache key (no raw text in logs).

    Args:
        criterion_text: Raw criterion sentence.
        prompt_template_version: Prompt version string, e.g. ``"v1.0.0"``.

    Returns:
        64-character lowercase hex string.
    """
    payload = f"{criterion_text}\x00{prompt_template_version}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _load_prompt_template(version: str) -> str:
    """Read a versioned prompt template from the prompts/ directory.

    Args:
        version: Version string, e.g. ``"v1.0.0"``.

    Returns:
        Full text content of the template file.

    Raises:
        FileNotFoundError: If no template exists for *version*.
    """
    template_path = _PROMPTS_DIR / f"criteria_parser_{version}.md"
    if not template_path.is_file():
        raise FileNotFoundError(f"Prompt template not found: {template_path}")
    return template_path.read_text(encoding="utf-8")


def _extract_json(response_text: str) -> dict[str, Any]:
    """Extract a JSON object from Claude's free-text response.

    Tries a fenced code block first, then falls back to the first ``{`` …
    last ``}`` span in the response.

    Args:
        response_text: Raw stdout from the Claude CLI.

    Returns:
        Parsed Python dict.

    Raises:
        ValueError: If no valid JSON object is found.
        json.JSONDecodeError: If the extracted text is malformed JSON.
    """
    # 1. Try ```json { ... } ``` block
    m = _JSON_BLOCK_RE.search(response_text)
    if m:
        return json.loads(m.group(1))

    # 2. Bare JSON anywhere in the text
    start = response_text.find("{")
    end = response_text.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(response_text[start:end])

    raise ValueError(
        f"No JSON object found in response "
        f"(first 300 chars): {response_text[:300]!r}"
    )


async def _call_claude_cli(prompt: str) -> str:
    """Invoke ``claude --print`` as an async subprocess.

    The prompt is written to the process's stdin so there are no
    shell-escaping issues and no Windows command-line length limits.

    Args:
        prompt: The full prompt text (system context + user instruction).

    Returns:
        Claude's response stripped of leading/trailing whitespace.

    Raises:
        FileNotFoundError: If ``claude`` is not on PATH.
        RuntimeError: If the subprocess exits with a non-zero return code.
        asyncio.TimeoutError: If the process runs longer than
            ``_CLI_TIMEOUT_SECONDS``.
    """
    proc = await asyncio.create_subprocess_exec(
        *_CLAUDE_ARGV,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(
        proc.communicate(input=prompt.encode("utf-8")),
        timeout=_CLI_TIMEOUT_SECONDS,
    )
    if proc.returncode != 0:
        err = stderr.decode("utf-8", errors="replace")
        raise RuntimeError(
            f"claude CLI exited {proc.returncode}: {err[:500]}"
        )
    response = stdout.decode("utf-8", errors="replace").strip()
    if not response:
        err = stderr.decode("utf-8", errors="replace").strip()
        detail = f" stderr: {err[:500]}" if err else ""
        raise RuntimeError(f"claude CLI returned no output.{detail}")
    return response


# ---------------------------------------------------------------------------
# Public class
# ---------------------------------------------------------------------------


class ClaudeClient:
    """Parses eligibility criteria using the local Claude Code CLI.

    No API key is required.  Each call spawns ``claude --print`` as a
    subprocess, passes the prompt on stdin, and reads the JSON response
    from stdout.

    Results are cached in ``parser_runs`` / ``parser_outputs`` by
    ``input_hash`` so identical criterion texts are never billed twice.

    Example::

        client = ClaudeClient()
        parsed = await client.parse_criterion(
            db=session,
            criterion_text="HbA1c >= 7.0% within 90 days",
            trial_version_id=1,
            model_version_id=1,
        )
    """

    async def parse_criterion(
        self,
        db: AsyncSession,
        criterion_text: str,
        trial_version_id: int,
        model_version_id: int,
        prompt_template_version: str = "v1.0.0",
    ) -> dict[str, Any]:
        """Parse one eligibility criterion sentence via the Claude CLI.

        Args:
            db: Active async SQLAlchemy session.
            criterion_text: The raw criterion sentence to parse.
            trial_version_id: FK into ``trial_versions`` — scopes the log row.
            model_version_id: FK into ``model_versions`` — records the model
                configuration used.
            prompt_template_version: Version of the prompt template to load
                (default ``"v1.0.0"``).

        Returns:
            Parsed criterion as a plain ``dict`` conforming to the
            :class:`~app.services.nlp.validators.ParsedCriterion` schema.

        Raises:
            FileNotFoundError: If the prompt template version does not exist.
            RuntimeError: If the Claude CLI exits non-zero.
            ValueError: If Claude's response contains no extractable JSON.
        """
        input_hash = _compute_input_hash(criterion_text, prompt_template_version)
        log = logger.bind(
            input_hash=input_hash,
            prompt_version=prompt_template_version,
            trial_version_id=trial_version_id,
        )

        # ── 1. Cache lookup ───────────────────────────────────────────────
        cached_row = (await db.execute(
            text(
                """
                SELECT po.raw_output
                FROM parser_runs pr
                JOIN parser_outputs po ON po.parser_run_id = pr.parser_run_id
                WHERE pr.input_hash = :h
                  AND pr.run_status = 'completed'
                  AND pr.error_message IS NULL
                LIMIT 1
                """
            ),
            {"h": input_hash},
        )).fetchone()

        if cached_row is not None:
            log.info("nlp.cache_hit")
            raw = cached_row[0]
            return json.loads(raw) if isinstance(raw, str) else dict(raw)

        # ── 2. Create parser_runs row (status=running) ────────────────────
        run_res = await db.execute(
            text(
                """
                INSERT INTO parser_runs
                    (trial_version_id, model_version_id, run_status,
                     input_hash, started_at)
                VALUES
                    (:tv, :mv, 'running', :h, UTC_TIMESTAMP())
                """
            ),
            {"tv": trial_version_id, "mv": model_version_id, "h": input_hash},
        )
        await db.flush()
        parser_run_id: int = run_res.lastrowid  # type: ignore[assignment]
        log = log.bind(parser_run_id=parser_run_id)

        # ── 3. Build prompt ───────────────────────────────────────────────
        system_context = _load_prompt_template(prompt_template_version)
        full_prompt = (
            f"{system_context}\n\n"
            "---\n\n"
            "IMPORTANT: Respond with ONLY a valid JSON object. "
            "No markdown fences, no explanations — just the JSON.\n\n"
            f"Criterion to parse:\n{criterion_text}"
        )

        # ── 4. Call Claude CLI ────────────────────────────────────────────
        start_ts = time.monotonic()
        try:
            log.info("nlp.cli_call_start")
            raw_response = await _call_claude_cli(full_prompt)
            latency_ms = int((time.monotonic() - start_ts) * 1000)

            parsed_dict = _extract_json(raw_response)
            log.info(
                "nlp.cli_call_success",
                latency_ms=latency_ms,
                confidence=parsed_dict.get("confidence_score"),
                needs_review=parsed_dict.get("needs_review"),
            )

        except Exception as exc:
            latency_ms = int((time.monotonic() - start_ts) * 1000)
            log.exception("nlp.cli_call_failed", latency_ms=latency_ms)

            await db.execute(
                text(
                    """
                    UPDATE parser_runs
                    SET run_status = 'failed',
                        error_message = :err,
                        completed_at = UTC_TIMESTAMP()
                    WHERE parser_run_id = :id
                    """
                ),
                {"err": str(exc)[:4000], "id": parser_run_id},
            )
            await db.commit()
            raise

        # ── 5. Persist results ────────────────────────────────────────────
        raw_json = json.dumps(parsed_dict)
        confidence = float(parsed_dict.get("confidence_score", 1.0))

        await db.execute(
            text(
                """
                INSERT INTO parser_outputs
                    (parser_run_id, raw_output, normalized_output, confidence_score)
                VALUES (:rid, :raw, :norm, :conf)
                """
            ),
            {
                "rid": parser_run_id,
                "raw": raw_json,
                "norm": raw_json,
                "conf": min(max(confidence, 0.0), 1.0),
            },
        )
        await db.execute(
            text(
                """
                UPDATE parser_runs
                SET run_status = 'completed',
                    completed_at = UTC_TIMESTAMP()
                WHERE parser_run_id = :id
                """
            ),
            {"id": parser_run_id},
        )
        await db.commit()
        log.info("nlp.parse_committed")
        return parsed_dict
