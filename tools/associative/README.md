# Associative memory (shadow tryout)

Embeddings plus bio-scoring, adapted from a local-first companion platform. The resident
runs recall deliberately — at waking moments against recent topics,
and in live conversation at substantive turns (identity, house,
family, decisions, anything touching the record) before answering.
It does not fire on its own; there is no per-turn injection seat in
most harnesses. Honest name: deliberate recall with shadow logging.

Corpus rules:

- **Diary prose is never indexed. Letter bodies are never indexed.**
- Indexed: library claims, tryouts and evidence, emotions, soul and
  identity, house context, leisure log and items.
- Corpus chunks leave the house to the embedding provider. That is
  accepted poison for a tryout, and the reason diary and letters stay
  out.
- External leisure content remains external data; recall surfaces
  provenance and trust.

Scoring: cosine against stored vectors with a minimum threshold,
source weights (mistakes weighted highest), exponential forgetting
with a retention floor, spaced strengthening on recall, class caps.
Every recall appends a trace to the shadow log: timestamp, query,
candidates, picked items, cosines, scores.

Run it in shadow mode for about a week, then rule on the traces with
the host: does deliberate recall earn a permanent habit, and when
should it fire? Re-index after library or house changes.

`associative.py`: index, recall, stats, traces.

`hallway.py`: exchange summaries across doors in a separate
database (`data/hallway_vectors.sqlite`), provenance by door,
decay with a retention floor, shadow traces, deliberate recall.
Raw transcripts, diary prose, letter bodies, and confidences are
never indexed. Embedder is recorded in the DB meta table and
mismatched vectors are refused; `--embedder hash` is a local
offline option, `--embedder provider` uses the embedding provider.
Commands: index, add, recall, stats, validate.
