# Normal-demand demonstration

Use the [Windows instructions](../README.md#windows-demo-and-verified-comparison)
on an idle presentation host. Verify the evidence first, disable mock feeds
and keep terminals, usernames and credentials out of the recording.

1. Run `.\scripts\start_mvp.ps1 -WaitForCompletion`. Open
   http://127.0.0.1:5173 and wait for the live indicator, normal scenario,
   seed 102, VYRO running and a successful full smoke result. Leave the
   scenario controls untouched during the acceptance run.
2. Show vehicle movement, speed legend with missing observations, and
   live KPI units. Show the nine signal states, phase durations, pressures,
   latest proposed actions and acknowledgement outcomes. A proposal alone
   does not establish application. All nine signals have only one green.
3. Inspect the health panel and any real approach alerts. Explain that
   a stale value or an empty feed cannot establish a healthy system.
   Show the advisory on a vehicle only if one was received.
4. Open **Policy comparison**. Confirm ten seed pairs and the two policy
   rows for each seed from 100 through 109. Compare every displayed
   value with the matrix and the mean and population deviation with the
   aggregate CSV, rounding only for display. Mention both losses on
   seeds 106 and 108. These synthetic full runs include drain time.
5. The live presentation runs for 600 simulation seconds. The launcher
   drains commands from second 590. Confirm the terminal evidence reached
   600 and keep the startup record, smoke output, routes, logs and tripinfo.
   Compare the live window with an identical route and observation horizon.
   Do not compare its unfinished population to the full 450-trip runs.
6. Stop with `.\scripts\start_mvp.ps1 -Stop` after saving evidence.
   If a gate fails, preserve that run, record the failure and use only a
   previously approved backup video labeled as recorded.

A labeled rehearsal is not the final team demonstration. Acceptance also
requires three uninterrupted runs on the presentation machine, independent
backup verification and signed-off results.
