# Paired series study methods

The baseline for Refs #2138 is `a11737999b1c46bf06063beda4c55051d62b54b5`. The branch also incorporates the measured test shard weights from `7b3c64dd829d97ee6ea55115c411488403ac330c`. [Issue and baseline matrix](https://github.com/moeendres-png/commander-playtest-lab/issues/2138)

The paired-series dialog sends the selected method with the launch request. The API accepts Decide, Estimate and Explore and stores the selection and its stop rule in the seed plan. Estimate uses one look at the planned budget. The live monitor and series history identify the method. Indexed report exports and resume read the recorded selection. Historical records with insufficient information display an unknown method.

Four synthetic integration cases exercise six- and eight-seat starts, stored series reload, resume and indexed JSON export. Two Node checks exercise dialog submission and result history, alongside an existing history guard check. The initial regression milestone made the missing selection and misleading legacy export visible before the fix. No live XMage run was performed for this change.
