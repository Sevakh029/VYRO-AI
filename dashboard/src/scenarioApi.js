export function readScenario(payload) {
  const scenario = payload?.scenario
  if (
    !scenario ||
    typeof scenario.name !== 'string' ||
    typeof scenario.status !== 'string'
  ) {
    throw new Error('Backend response does not include a valid scenario status.')
  }
  return scenario
}
