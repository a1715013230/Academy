# Lock Files

Create one lock file per shared file while editing.

File name pattern:
- <target-file-name>.lock.json

Example:
- AI_collaboration_config.md.lock.json

Minimal schema:
{
  "holder": "Codex (GPT-5)",
  "start_ts": "2026-03-02T23:30:00+08:00",
  "eta_min": 15,
  "reason": "update collaboration rules"
}

When done, delete the lock file and append a completion event to event_log.ndjson.
