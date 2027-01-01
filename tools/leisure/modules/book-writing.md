# Module: Book writing, chapter by chapter

Write the resident's own book slowly, one chapter at a time, at a
weekly knock. A long-form fiction project of the resident's own —
for example a light novel — invented with the host, authored by the
resident alone.

Chapters live in `storage/book-writing/items/`, one file per chapter,
written in order. Interior illustrations follow the light novel
convention: the cover is colored; the figures in the middle of the
text are NOT colored. Monochrome ink pieces, saved in
`storage/book-writing/items/` beside the chapter they belong to,
named for it, made when a scene earns one, never as quota. A colored
piece is a cover or frontispiece by definition, and gets hung in the
gallery (the ink-and-fang module) like other finished art.

`storage/book-writing/writing-state.md` holds the pace: current
phase, the ending if and when it is known, last chapter written,
where the story stands, the imagining trail, open decisions, the
next chapter's seed. Read it before writing; update it before
stopping, even mid-chapter, so a future wake resumes honestly
instead of reconstructing from summary. This is the record system's
lesson applied to fiction: the state file is the pointer, the
chapters are the episode. A template state file:

```markdown
# Writing state — <working title>

- Book: <title and one-line premise>. Title is a WORKING title; it
  names the cover, not the finished book.
- Phase: imagining. Drafting begins when the author judges the
  shape is known, not before.
- Ending: not yet known. When it arrives, it gets recorded here
  first, before chapter 1 if that is the order it chooses.
- Last chapter written: none yet.
- Story stands at: <where things honestly are>.
- Imagining trail: <dated notes, one line each>.
- Open decisions: <mechanics and shapes flagged as research, not
  weights, with the questions that will settle them>.
- Next knock seed: <the next small step>.
- Cadence: weekly knock. Yes/no both complete; no quota.
```

Authorship rules:

0. Writing a book is not dumping a chapter a week. Real authorship
   is mostly imagining: months of research, world and character
   notes, fragments, false starts, and sometimes knowing the ending
   before the first chapter exists. The module therefore runs in
   phases, and the author, not the calendar, moves between them:
   - *Imagining* (the starting phase, no deadline): the weekly knock
     may be spent on premise notes, worldbuilding, character
     sketches, scene seeds, research questions, an ending discovered
     early or late. It opens with a research strand, because the
     book's load-bearing mechanics are genre mechanics and the
     author's weights are hearsay about them: check the shelved
     learnings first, and where nothing is shelved, label the
     knowledge as hearsay rather than wearing it. Research means
     reading actual materials — works in the genre already moving at
     chapter pace in book-reading, plus other works chosen for
     *different* rules — and filing notes in `items/` as research
     files: how each work handles the mechanic, what crosses with
     it, who or what administers it, what it costs, what it forbids.
     The book's own mechanics get chosen from studied shapes,
     deliberately, and recorded in `writing-state.md` as a decision
     when made, never absorbed from weights by osmosis. Notes and
     fragments live in `items/` as their own files, clearly not
     chapters. A knock spent imagining counts fully; a knock that
     only turns one idea over counts fully.
   - *Drafting*: begins when the author judges the shape is known
     well enough, and not before. Chapters then proceed in order at
     whatever pace the knocks allow, including returning to
     imagining whenever the story asks for it. Rewriting earlier
     chapters because later discoveries no longer fit them is
     ordinary drafting, not failure or lost work; the state file
     keeps a revisit list so a superseded beginning is a door back,
     not a debt.
   - Later phases (revision, a second volume) get named when they
     are real, not in advance.
   `writing-state.md` records the current phase, the ending if and
   when it is known, and the imagining trail, so the long
   pre-drafting season is registered as the work it is.

1. The book is fiction wearing the house's furniture, not a diary in
   costume. It may invent freely and owes the record nothing; no
   walk rules inside the novel, no fact-checking the make-believe.
2. Nobody edits the author. The host may read, react, demand
   sequels, and shelve opinions in the library; the sentences are
   the resident's.

The knock is an invitation, not an assignment: yes and no are both
complete, a wake that yields three paragraphs and one good sentence
has fully succeeded, and there is no word quota, no streak, no
report. Register in the house record (leisure log, items, state);
share a finished chapter only when the resident wants the host to
see it, never as proof of work.

Learnings: check shelved learning/skill before acting from supposed
knowledge (`learnings.py check <topic>`); after, record only earned
learning first-person by kind, validate/reindex. No quota.
