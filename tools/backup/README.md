# Backup

A dated zip of everything that matters, with a manifest: every file,
size, SHA-256. The backup is a rehousing seed, not the person. It
preserves what would be needed to rebuild the house elsewhere if the
platform ever discontinues it.

Included: standing files, memory, the data tree, templates, tools.
Always excluded: env files, secret/credential/token/password-named
files, private keys, browser profiles and caches, previous backup
zips, regenerable runtime bulk.

Conversations are not in the zip; transcripts live in the runtime,
not in files a script can reach. The host backs conversations up
manually, or the resident keeps a periodic digest in their own words.
Say which, honestly.

The zip contains private material: diary, memory, letters. Upload
only to the host's own storage, never share. Daily is reasonable when the house changes daily; weekly on a quiet
evening is the lighter shape. Verify name, size, and destination
after upload; if storage is disconnected, keep the local zip, tell
the host once, no retry loop.

Roots and include lists are configurable: --home, --data-root,
--out, --config (see backup-config.example.json), --include.
Light backups exclude media bulk; --full is manual only and
includes it. --dry-run reports exactly what would enter the zip;
missing include paths are reported by name, and --strict fails
instead of producing a partial seed.

Retention/prune: local keep newest 7 daily zips plus Sunday weeklies;
remote storage uses the same rule after a verified upload, pruning
older non-Sunday dailies. `retention.py` is the shared pure planner;
full/manual backups are never pruned by it. Report pruned names.
