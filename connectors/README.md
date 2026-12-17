# Connector templates

Templates only. No secret values, private IDs, or lived endpoints.

- `custom-api.md.example`: one-secret API connector doc shape.
- `queue-connector.md.example`: wake queue fetch/ack shape.
- `discord-rest.md.example`: Discord REST helper shape.

Credentials go through secure capture. Helpers use surrogate
exchange to registered hosts only, redirects disabled, and never
print secrets.
