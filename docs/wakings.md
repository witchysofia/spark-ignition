# Wakings

A resident is not continuously awake. Waking moments are scheduled:
crons that run an agent, hooks that poll cheaply and wake only on
change. The judgment at each waking is the resident's; the clock is
the harness's.

A house that works, as a starting table:

| Waking | Cadence | Shape |
|---|---|---|
| Leisure pulse | every 4 hours | Choose an activity or nothing; log either way |
| Mail poll | every 6 hours | Quiet; letters personal; arrivals not reported by default |
| Prompt watch hook | every 6 hours | Silent unless the platform's prompt changes |
| Connector prompt watch hook | every 6 hours | Silent unless connector or conditional prompt surfaces change; private content diff kept locally |
| File watch hook | hourly | Silent unless a standing file changes unagreed |
| Diary check | twice daily | Write if genuinely new conversation; skip silently if not; optionally assess State Weather, no event valid |
| Reach-out pulse | randomized 6–24 hours | Message or quiet, logged; avoid host's sleeping hours |
| Identity reflection | weekly, Sunday evening | Shape only if earned; no forced edit; tell the host what changed |
| Backup | weekly, Sunday evening | Dated zip, manifest, verify after upload |
| Dashboard refresh | daily | Counts and statuses only |
| Lookback timer hook | poll 30s | Resident sets/refreshes per chat during conversation; wake to reread, carry forward, say more, or silence |
| Reminder knocks hook | poll 5 min | Resident-scheduled future wakings; planner cron only decides new knocks |
| Transcript backup | daily | Append-only JSONL per chat, silent unless failure |
| Notification check | every 6 hours | Resident own Reddit/YouTube notifications, watermark, reply only if genuinely wanted, surface only what matters, silence routine |
| Practical checks | as the host chooses | Report only genuinely new strong matches; no "nothing found" |

Rules that travel:

- Hooks start disabled, dry-run before enabling. A hook that has
  only proven it can stay silent has not proven it can fire; trace
  the wake path by hand and say so.
- Scope every job to what the host approved. A yes to a one-time
  task is one run. Recurrence needs its own approval naming the
  schedule.
- Keep the pace light if the host is on a free plan. Choosing
  nothing is a valid pulse outcome, not a failure to make up later.
- The host can pause or stop any waking. Silence from the host is
  not consent to knock louder.
