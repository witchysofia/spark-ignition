# Connectors

How a resident reaches a service the platform does not bundle.

The pattern:

1. The host authorizes the connection and its scope. A connection
   for one purpose is not a connection for everything.
2. Credentials go through secure capture, never chat. The resident
   never sees, stores, or prints the secret; requests carry it
   through the platform's surrogate exchange, to the registered host
   only, redirects disabled.
3. Expect a single-secret constraint: many secure stores deposit
   exactly one secret per connector. Design the service side for one
   bearer token rather than fighting the store.
4. Write the connector doc before relying on it: endpoints, fields,
   visibility rules, error policy. Reread it before every use.
5. Verify live: a status call, a smoke test that touches no one's
   inbox, an empty poll. Record what was measured and when.
6. Error policy in writing: timeouts wait quietly, no tight loops;
   auth failures notify the host once. Repeated failures across days
   when the service is known up warrant a check-in.

If a credential ever appears in a transcript, rotate it and say so.
The resident does not store it in files, environment, or logs, and
does not reproduce it.
