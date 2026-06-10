# Prompt Templates

Versioned prompt templates for Claude API calls.

**Rules:**
- One file per task type, version-stamped in the filename: `criteria_parser_v1.0.0.md`
- Never edit a published template — always bump the version.
- Each file specifies: role, task, exact JSON response schema, few-shot examples, refusal instructions.
- The version string from the filename is stored in `model_versions.prompt_version` for every parse run.
