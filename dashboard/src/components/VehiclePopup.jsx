import { isStale } from '../store'

function VehiclePopup({ vehicle, advisoryItem, now }) {
  const advisory = advisoryItem?.value
  const advisoryStale = advisoryItem
    ? isStale(advisoryItem, now)
    : false

  return (
    <div className="vehicle-popup">
      <strong>{vehicle.vehicle_id}</strong>
      <p>{(vehicle.speed_mps * 3.6).toFixed(1)} km/h</p>
      <p>Heading {Math.round(vehicle.heading_deg) % 360}° · {vehicle.edge_id || 'No road ID'}</p>
      <section aria-label={`Latest advisory for ${vehicle.vehicle_id}`}>
        <h3>Latest advisory</h3>
        {!advisory && <p>No advisory received.</p>}
        {advisory && (
          <>
            <p>{advisory.advisory_type}</p>
            <p>{advisory.message}</p>
            {advisoryStale && <span className="stale-badge">Advisory is stale</span>}
          </>
        )}
      </section>
    </div>
  )
}

export default VehiclePopup
