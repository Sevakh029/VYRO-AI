function ScenarioSeedLabel({ scenario = 'Not available', seed = 'Not provided' }) {
  return (
    <p className="scenario-seed-label">
      Scenario: {scenario} · Seed: {seed}
    </p>
  )
}

export default ScenarioSeedLabel
