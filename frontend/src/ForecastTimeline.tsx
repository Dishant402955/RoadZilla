import { Slider, Typography } from "antd";
const { Text } = Typography;

export function ForecastTimeline({ hour, dateLabel, onChange }: {
  hour: number; dateLabel: string; onChange: (hour: number) => void;
}) {
  return (
    <div className="forecast-timeline" aria-label="Weather forecast timeline">
      <div className="forecast-timeline-heading">
        <Text strong>Weather forecast</Text>
        <Text type="secondary">{hour === 0 ? "0h · Current baseline" : `+${hour}h`} · {dateLabel}</Text>
      </div>
      <Slider min={0} max={48} step={1} value={hour} onChange={(value) => onChange(Number(value))} marks={{ 0: "0h", 12: "+12h", 24: "+24h", 36: "+36h", 48: "+48h" }} aria-label="Select forecast hour" />
      <Text type="secondary" className="forecast-timeline-note">0h is the current forecast baseline; move forward up to 48 hours. Checkpoint popups keep their ETA forecast.</Text>
    </div>
  );
}
