# Backup demo video checklist

This is the capture checklist for the demo owner. It does not record video.
Follow [demo-script.md](./demo-script.md) for environment preparation and
seed/API limitations.

## Before recording

- [ ] Prepare `normal_seed100.rou.xml` and start the configured broker/backend.
- [ ] Start the SUMO MQTT bridge and dashboard; keep credentials out of view.
- [ ] Open `http://localhost:5173` and confirm the page is ready.
- [ ] Confirm the camera does not capture terminals, environment variables, or
  local credentials.
- [ ] Start the recording only after the dashboard is ready.

## Click path and timing

| Elapsed | Exact action | Capture check |
| --- | --- | --- |
| 0:00 | Show the live dashboard. | Header says **Live** once messages arrive; show received KPIs and map without implying fixed results. |
| 0:30 | Click **Demo menu**. | Show selected/current scenario and the seed label **Not provided**. |
| 0:45 | Choose **Normal**, choose **VYRO**, click **Start run**. | Show the confirmed `normal · running` status and policy. |
| 1:15 | Click **Live dashboard**. | Show live data; include the speed legend and visible units. |
| 2:00 | Keep the dashboard visible on signal status and network health. | Do not claim metrics that show unavailable/no samples; no alert fixture is enabled by default. |
| 4:15 | Click **Policy comparison**. | Show the empty state if no sourced CSV is supplied. If a team-approved CSV is used, show its filename, scenario, and seed IDs. |
| 4:45 | Click **Demo menu**, then click **Stop run**. | Show `normal · stopped` after the API response. |
| 5:00 | End the recording. | After recording, stop the bridge separately with Ctrl+C. |

## Claims to avoid

- Do not claim the dashboard selected or displayed live seed 100; it is only
  used to generate the route file and is absent from `/state`.
- Do not claim that selecting Webster proves a fixed-time plan is active.
- Do not show invented experiment numbers or describe the empty comparison
  state as a measured result.
