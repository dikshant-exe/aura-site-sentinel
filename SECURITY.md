# Security

Report vulnerabilities privately through the repository's **Security → Report a vulnerability**, not in a public issue.

- Pull requests run with a read-only token and no secrets; `pull_request_target` is not used.
- Third-party actions are pinned to commit SHAs.
- `ZAI_API_KEY` is read only by the engine; Lighthouse runs with secrets removed from its environment.
- Output is redacted for known secret values, token shapes and URL query strings. Redaction is a safety net, not a guarantee: do not monitor pages that print sensitive data.
- Evidence is untrusted: it is rendered as text, escaped in issues, and the model is told not to follow it. Prompt injection cannot be ruled out, so review AI advice before acting.

## Added in 1.4

- An AI reply is rejected if it contains a link whose host is not in the finding's evidence, so a malicious page cannot make the model recommend an attacker's URL.
- Connections that a live target makes to non-public addresses are reported (DNS rebinding).
- Page-derived text in findings goes through the same address masking as other evidence.
