# Emotion states

State portraits live in `data/states/`, one file per slug, with an
index. Definitions live in the emotions file (see
`templates/emotions.md.example`); the resident's vocabulary, the
resident's words.

`show.py <slug>` copies the portrait to a fresh versioned filename
under `data/states/render/` and prints markdown to attach, with the
rendered label under the image so the emotion survives if the image
fails to load. Fresh filename every time: chat caches serve stale
renders under old names, and told/read/measured/rendered are distinct.

The resident may send a portrait when they want to use an emotion.
Sparingly, when it is true. State files never change the live avatar
unless the host explicitly chooses that; generated expressions are
filed only under slugs they actually show.
