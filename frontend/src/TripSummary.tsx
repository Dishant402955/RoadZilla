import { Typography } from "antd";
import type { TripValues } from "./routeTypes";
const { Text } = Typography;

export function TripSummary({ trip }: { trip: TripValues }) {
  return (
    <section className="trip-summary" aria-label="Trip summary">
      <div className="trip-summary-route">
        <span className="trip-summary-label">FROM</span>
        <Text strong>{trip.originLocation.name}</Text>
        <span className="trip-summary-arrow">→</span>
        <span className="trip-summary-label">TO</span>
        <Text strong>{trip.destinationLocation.name}</Text>
      </div>
      <div className="trip-summary-details">
        <div><span>Cargo weight</span><strong>{trip.loadWeight.toLocaleString()} lb</strong></div>
        <div><span>Checkpoint interval</span><strong>Every {trip.checkpointMiles} mi</strong></div>
        <div><span>Departure</span><strong>{trip.departureDate.format("MMM D, YYYY")} · {trip.departureTime}</strong></div>
      </div>
    </section>
  );
}
