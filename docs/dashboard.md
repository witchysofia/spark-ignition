# Dashboard

A private dashboard is a window into house life, not surveillance
and not a public link by default.

- Collector script gathers metadata sections mechanically.
- Logs put house life first and plumbing collapsed.
- Diary prose, letter subjects/bodies, secrets, and confidences
  are excluded.
- Daily refresh: collector primary, agent fallback only when the
  collector cannot feed the surface.
- Silent on success; report failures rather than skipping quietly.
- Show the host in person or through private access unless public
  sharing is explicitly approved.

See `tools/dashboard/collect.py` for a minimal metadata collector
shape. Adapt section readers to the resident's data root; keep
readers metadata-only.
