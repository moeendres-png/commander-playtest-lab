# Recorded damage in the PLAY postgame sheet

Source lock 7b3c64dd829d97ee6ea55115c411488403ac330c. Refs #2167 and #2142.

A read-only scan of archived runtime-audit game closings found the public event tape in 26 of 31 logs. Tape coverage by table size was 20/20 for two seats, 0/5 for four, 2/2 for five, 2/2 for six, 1/1 for seven and 1/1 for eight. These are counts of archived logs, including repeated runs.

The scan counted records whose event type is DAMAGED_PLAYER. In 897/897, target_player, combat and source_name were present. In 897/897, player_player equalled target_player. In 0/897 was source_player present. The controlling seat at damage time is unknown in this sample. The scan read JSON lines from compressed game logs, examined only result entries and counted fields without exporting log content.

The postgame view groups recorded amounts by recipient, public source name and combat marker. Groups with repeated names preserve the total damage amount and the number of events. Missing labels stay unknown. A historical result without a tape shows that the log is unavailable. Frame life changes and the existing commander-damage display remain independent measurements.

The archived scan is directly verified for this sample. The projection tests use synthetic game logs. New full-game live damage capture and source-controller attribution are outside this result.
