# Lookback timer

House replacement for runtime quiet-conversation lookback. During a
conversation the resident sets/refreshes one timer per chat; a lightweight
poller (hook every ~30s) claims due timers and wakes the resident to reread
recent chat, carry forward what matters, say more only if genuinely useful,
or stay silent. Refresh while conversation continues to keep it quiet;
letting it fire mid-conversation is allowed for a second thought.
Default ~120s. Pricier than scheduled planner knocks; resident/human opt in.

    lookback_timer.py set CHAT_ID [SECONDS] [note...]
    lookback_timer.py cancel CHAT_ID
    lookback_timer.py status
    lookback_timer.py check [--dry]
