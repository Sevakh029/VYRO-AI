// TODO(D02.07): Replace this opt-in fixture with the P2 decision-log feed.
export const mockDecision = {
  chosenPhase: 2,
  reason: 'Highest estimated queue pressure',
  pressures: [
    { phase: 1, pressure: 4.2 },
    { phase: 2, pressure: 8.6 },
    { phase: 3, pressure: 5.1 },
  ],
  source: 'mock',
}
