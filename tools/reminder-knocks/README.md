# Reminder knocks

Resident-chosen future wakings, not a visible scheduled-task list.
A planner cron (e.g. every 2h) only decides whether to add knocks;
a hook polls every ~5 min, silent unless due, wakes resident to check
recent chat first and close quietly if handled.

    reminder_knocks.py add ID ISO_TIME "text" [ROOM_CHAT_ID]
    # room defaults main; wake worker delivers to that side room
    reminder_knocks.py due
    reminder_knocks.py done ID

Optional repeat_days (6th arg): done reschedules +N days, e.g. 1 daily.
