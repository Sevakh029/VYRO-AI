// GeoJSON uses longitude first. Leaflet uses latitude first for every overlay.
export function position(pair) {
  if (!Array.isArray(pair)) return null
  const [lng, lat] = pair
  return Number.isFinite(lng) && Math.abs(lng) <= 180 &&
    Number.isFinite(lat) && Math.abs(lat) <= 90 ? [lat, lng] : null
}

export function roadFeature(feature) {
  const geometry = feature?.geometry
  return geometry?.type === 'LineString' && Array.isArray(geometry.coordinates) &&
    geometry.coordinates.length >= 2 && geometry.coordinates.every(position)
}

export function vehicleBearing(degrees) {
  return Number.isFinite(degrees) ? ((degrees % 360) + 360) % 360 : null
}
