# ADR 0006: an MCP server that enforces the rules, and thin skills

Status: accepted (2026-12-31) · [Spec](../specs/agent-plugin/spec.md)

**Context.** Several agent sessions use the same consoles and phones. The rules were text; text is forgotten, and a mistake can damage a card.

**Decision.** One MCP server is the way to the devices. It checks turn, folder and kind of file itself. Skills only say when and in which order to use it.

**Alternatives.** More documentation: did not prevent the mistakes. Skills with shell commands: every agent still handles addresses and proxies. One server per
device kind: more processes and two sets of rules.

**Consequences.** The scripts stay for people and for repairs. A session can still go around the server on purpose; it prevents mistakes, not malice.
