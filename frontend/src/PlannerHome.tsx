import type { FormInstance } from "antd";
import { EnvironmentOutlined, HistoryOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Divider, Form, Typography } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { TripLocationFields } from "./TripLocationFields";
import { TripSettingsFields } from "./TripSettingsFields";
const { Title, Text, Paragraph } = Typography;

export type TripFormValues = {
  origin: string; destination: string; departureDate: Dayjs; departureTime: string;
  loadWeight: number; checkpointMiles: number;
};

type PlannerHomeProps = {
  form: FormInstance<TripFormValues>;
  geocoding: boolean;
  locationError: string | null;
  savedCount: number;
  onSubmit: (values: TripFormValues) => void;
  onValuesChange: () => void;
  onLocationChange: (field: "origin" | "destination", value: string, selected?: import("./geocoding").GeocodedLocation) => void;
  onSwap: () => void;
  onShowHistory: () => void;
};

export function PlannerHome({ form, geocoding, locationError, savedCount, onSubmit, onValuesChange, onLocationChange, onSwap, onShowHistory }: PlannerHomeProps) {
  return (
    <>
      <div className="page-heading"><div><Text className="eyebrow">TRIP PLANNING / NEW TRIP</Text><Title level={1}>Plan a truck route</Title><Paragraph className="page-intro">Set up your journey to compare route conditions, weather exposure, and estimated travel time.</Paragraph></div></div>
      <div className="planner-history-action"><Button icon={<HistoryOutlined />} onClick={onShowHistory}>Recent analyses{savedCount ? ` (${savedCount})` : ""}</Button></div>
      <div className="planner-layout">
                <Card
                  className="trip-card"
                  title={
                    <span className="card-title">
                      <EnvironmentOutlined /> Journey details
                    </span>
                  }
                >
                  <Form<TripFormValues>
                    form={form}
                    layout="vertical"
                    requiredMark="optional"
                    initialValues={{
                      checkpointMiles: 25,
                      departureDate: dayjs().add(1, "day"),
                      departureTime: dayjs().add(1, "hour").format("HH:00"),
                    }}
                    onFinish={onSubmit}
                    onValuesChange={onValuesChange}
                  >
                    <TripLocationFields onLocationChange={onLocationChange} onSwap={onSwap} />

                    <Divider className="form-divider" />
                    <TripSettingsFields />

                    {locationError && (
                      <Alert
                        className="location-error"
                        type="error"
                        showIcon
                        title={locationError}
                      />
                    )}
                    <Button
                      className="submit-button"
                      type="primary"
                      htmlType="submit"
                      size="large"
                      loading={geocoding}
                      disabled={geocoding}
                    >
                      {geocoding
                        ? "Finding locations…"
                        : "Calculate truck routes"}{" "}
                      {!geocoding && <span className="button-arrow">→</span>}
                    </Button>
                  </Form>
                </Card>
      </div>
    </>
  );
}
