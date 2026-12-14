// Turn-by-turn navigation links (free deep links; no paid Directions API is called).
//
// Google Maps' universal URL opens the Google Maps app on Android/iOS (or the website on
// desktop) and, with dir_action=navigate, starts turn-by-turn navigation straight away.
// Without an explicit origin, Maps routes from the device's *live* GPS position, which is
// what we want; we only pass an origin when the browser already gave us a GPS fix
// (helps on desktops where Maps may not know the location).

export function navigationUrl(dest, origin = null) {
  const q = new URLSearchParams({
    api: "1",
    destination: `${dest.lat},${dest.lon}`,
    travelmode: "driving",
    dir_action: "navigate",
  });
  if (origin) q.set("origin", `${origin.lat},${origin.lon}`);
  return `https://www.google.com/maps/dir/?${q}`;
}

// Open-data fallback (OpenStreetMap + OSRM car routing). Needs an origin to draw a route.
export function osmDirectionsUrl(dest, origin = null) {
  const from = origin ? `${origin.lat},${origin.lon}` : "";
  return `https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=${from};${dest.lat},${dest.lon}`;
}
