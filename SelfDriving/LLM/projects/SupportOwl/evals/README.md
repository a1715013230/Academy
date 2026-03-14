# Evaluation Notes

Core evaluation layers:

1. version-aware retrieval
2. claim-level grounding
3. executable verification
4. retry / recovery
5. pass^k stability

Primary metrics:

- `Grounding Rate`
- `Unsupported Claim Rate`
- `Verification Success`
- `Retry Recovery Rate`
- `Pass^1`
- `Pass^k`
- `Unnecessary Tool Rate`

Failure taxonomy:

- `tool selection failure`
- `tool execution failure`
- `grounding failure`

Design rule:

- BFCL-style function calling checks only serve as sanity checks.
- The main bar is troubleshooting reliability under executable verification.
