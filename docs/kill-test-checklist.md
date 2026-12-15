# Dashboard restart / stale-data checklist

Use the local integrated broker, backend, bridge, and SUMO setup. Keep the
dashboard tab open throughout the checks; do not reload it between steps.

1. Start the integrated stack and run one configured scenario. Start the
   dashboard with `cd dashboard; npm run dev`, then open `http://localhost:5173`.
2. Wait for the header to show **Live** and for fresh WebSocket data to appear.
   Record which panels show live values before interruption.
3. Stop the MQTT broker while leaving the dashboard open. Confirm the header
   changes to **Reconnecting**, the **Stale data** badge appears when retained
   stream data exists, and the last values are retained rather than presented
   as fresh.
4. Restart the broker. Confirm the WebSocket reconnects without a page reload.
   The header returns to **Live**; stale values remain marked until fresh
   messages for their streams arrive.
5. Repeat steps 3–4 by stopping and restarting the backend instead of the
   broker. Confirm the dashboard reconnects and recovers when the backend is
   available again.
6. If a data stream does not resume, verify its error/stale state remains
   visible; do not treat a successful socket connection as proof that the
   stream has resumed.

The client retries closed WebSocket connections with exponential backoff,
starting at 1 second and capped at 30 seconds. This checklist has not been run
against the integrated stack; N30.11 is absent and the Docker CLI is not
available in this environment.
