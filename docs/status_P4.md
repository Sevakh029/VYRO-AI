# P4 status

Audit scope: Week 1 steps 1.01-1.40 plus N30.11-N30.13, D01.10-D01.12, D02.10-D02.12.
The attached plan text was not present as a repository file; no Week 1 step-by-step acceptance criteria beyond the prompt checklist could be verified without guessing.

| Step ID | Status | Evidence (file path + test name) | What is wrong or absent |
|---|---|---|---|
| 1.01-1.40 | unverified | `dashboard npm test -- --run`; no plan/checklist file in the repository | The per-step plan is not available locally, so individual acceptance criteria cannot be checked. |
| N30.11 | done | `dashboard/src/types.ts`, `dashboard/src/types.test.ts`; Vitest `accepts contract messages and ignores unknown fields`, `validates...` | - |
| N30.12 | done | `dashboard/src/store.ts`, `dashboard/src/store.test.ts`; Vitest stale/reconnect/mock/live tests | - |
| N30.13 | done | `dashboard/src/useWebSocket.ts`; `dashboard/src/store.test.ts::keeps the latest state per pid and marks it stale on reconnect without duplication` | Reconnect/backoff implementation exists and reconnect state recovery is tested. |
| D01.10 | done | `dashboard/src/components/MapArea.jsx`, `MapArea.jsx` signal geometry usage; `dashboard/src/components/SignalMarker.test.jsx` | - |
| D01.11 | done | `dashboard/src/components/KpiPanel.test.jsx`, `dashboard/src/kpiMetrics.test.ts`; Vitest KPI tests | - |
| D01.12 | done | `dashboard/src/mockSignals.ts`, `mockSignals.test.ts`, `MapArea.jsx`; Vitest mock signal tests | Mock fallback is used until live intersection data arrives. |
| D02.10 | partial | `dashboard/src/types.ts`, `types.test.ts`, `store.ts`, `store.test.ts` | Dashboard data types/stale flags are implemented, but D02-specific acceptance evidence is not identifiable. |
| D02.11 | partial | `dashboard/src/useWebSocket.ts`, `dashboard/src/store.ts`, `store.test.ts` | Reconnect and stale recovery exist, but D02-specific acceptance evidence is not identifiable. |
| D02.12 | partial | `dashboard/src/App.jsx`, `dashboard/src/components/`; Vitest suite | Dashboard components exist, but D02-specific acceptance evidence is not identifiable. |
