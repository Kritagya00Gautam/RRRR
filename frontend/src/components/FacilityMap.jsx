import { CircleMarker, MapContainer, TileLayer, Tooltip } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { ago, hoursSince } from "../lib/format.js";

const NEPAL_CENTER = [28.2, 84.1];

const COLORS = {
  ok: "#1e7b4f",
  low: "#d4930d",
  stockout: "#c0392b",
  none: "#8a8e99",
};

// Facilities: colour = stock vs reserve, solid = verified (<=72 h), hollow = stale.
export function FacilityMap({ facilities, onSelect, height = 420, highlight }) {
  return (
    <div className="map" style={{ height }}>
      <MapContainer center={NEPAL_CENTER} zoom={7} scrollWheelZoom={false} style={{ height: "100%", width: "100%" }}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {facilities.map((f) => {
          const stale = hoursSince(f.lastVerifiedAt) > 72;
          const color = COLORS[f.status] || COLORS.none;
          return (
            <CircleMarker
              key={f.id}
              center={[f.lat, f.lon]}
              radius={highlight === f.id ? 12 : 8}
              pathOptions={{ color, weight: 3, fillColor: color, fillOpacity: stale ? 0.05 : 0.85 }}
              eventHandlers={{ click: () => onSelect?.(f) }}
            >
              <Tooltip>
                <strong>{f.name}</strong>
                <br />
                {f.usable} usable vials · verified {ago(hoursSince(f.lastVerifiedAt))}
              </Tooltip>
            </CircleMarker>
          );
        })}
      </MapContainer>
      <div className="map-legend">
        <span><i style={{ background: COLORS.ok }} /> In stock</span>
        <span><i style={{ background: COLORS.low }} /> Below reserve</span>
        <span><i style={{ background: COLORS.stockout }} /> Stockout</span>
        <span><i className="hollow" /> Stale (&gt;72 h)</span>
      </div>
    </div>
  );
}

// District bubbles sized by forecast P50 (stand-in for a choropleth until district GeoJSON is added).
export function DistrictMap({ districts, valueOf, selected, onSelect, height = 420 }) {
  const values = districts.map(valueOf);
  const max = Math.max(...values, 1);
  return (
    <div className="map" style={{ height }}>
      <MapContainer center={NEPAL_CENTER} zoom={7} scrollWheelZoom={false} style={{ height: "100%", width: "100%" }}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {districts.map((d, i) => {
          const v = values[i];
          const t = v / max;
          return (
            <CircleMarker
              key={d.name}
              center={[d.lat, d.lon]}
              radius={8 + 22 * Math.sqrt(t)}
              pathOptions={{
                color: selected === d.name ? "#141a2e" : "#3d44b8",
                weight: selected === d.name ? 3 : 1,
                fillColor: `rgba(61, 68, 184, ${0.15 + 0.7 * t})`,
                fillOpacity: 1,
              }}
              eventHandlers={{ click: () => onSelect?.(d) }}
            >
              <Tooltip>
                <strong>{d.name}</strong>: {Math.round(v * 10) / 10}
              </Tooltip>
            </CircleMarker>
          );
        })}
      </MapContainer>
    </div>
  );
}
