import { lazy, Suspense, useState } from "react";
import type { TripValues } from "./RouteResults";
import { geocodeLocation, type GeocodedLocation } from "./geocoding";
import { LocationAutocomplete } from "./LocationAutocomplete";
const RouteResults = lazy(() => import("./RouteResults"));
import {
  EnvironmentOutlined,
  FieldTimeOutlined,
  SwapOutlined,
  TruckOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  ConfigProvider,
  DatePicker,
  Divider,
  Form,
  Input,
  InputNumber,
  Select,
  Typography,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import "antd/dist/reset.css";

const { Title, Text, Paragraph } = Typography;

type TripFormValues = {
  origin: string;
  destination: string;
  departureDate: Dayjs;
  departureTime: string;
  loadWeight: number;
  checkpointMiles: number;
};

function App() {
  const [form] = Form.useForm<TripFormValues>();
  const [submittedTrip, setSubmittedTrip] = useState<TripValues | null>(null);
  const [geocoding, setGeocoding] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);
  const [selectedLocations, setSelectedLocations] = useState<{
    origin: GeocodedLocation | null;
    destination: GeocodedLocation | null;
  }>({ origin: null, destination: null });

  function updateLocationSelection(
    field: "origin" | "destination",
    value: string,
    selected?: GeocodedLocation,
  ) {
    setSelectedLocations((current) => {
      const existing = current[field];
      const next = selected ?? (existing?.name === value ? existing : null);
      return { ...current, [field]: next };
    });
    setLocationError(null);
  }

  async function handleSubmit(values: TripFormValues) {
    setGeocoding(true);
    setLocationError(null);
    setSubmittedTrip(null);
    try {
      const [origin, destination] = await Promise.all([
        selectedLocations.origin?.name === values.origin
          ? Promise.resolve(selectedLocations.origin)
          : geocodeLocation(values.origin),
        selectedLocations.destination?.name === values.destination
          ? Promise.resolve(selectedLocations.destination)
          : geocodeLocation(values.destination),
      ]);
      if (
        Math.abs(origin.latitude - destination.latitude) < 0.00001 &&
        Math.abs(origin.longitude - destination.longitude) < 0.00001
      ) {
        setLocationError(
          "Origin and destination resolve to the same place. Enter a more specific destination.",
        );
        return;
      }
      setSubmittedTrip({
        ...values,
        originLocation: origin,
        destinationLocation: destination,
      });
    } catch (error) {
      setLocationError(
        error instanceof Error
          ? error.message
          : "Location search failed. Try again.",
      );
    } finally {
      setGeocoding(false);
    }
  }

  function swapLocations() {
    const origin = form.getFieldValue("origin");
    const destination = form.getFieldValue("destination");
    form.setFieldsValue({ origin: destination, destination: origin });
    setSelectedLocations((current) => ({
      origin: current.destination,
      destination: current.origin,
    }));
    setSubmittedTrip(null);
  }

  return (
    <ConfigProvider
      theme={{
        token: {
          colorPrimary: "#245c9b",
          colorInfo: "#245c9b",
          colorSuccess: "#287a54",
          colorWarning: "#b87521",
          colorError: "#b54738",
          colorText: "#202b38",
          colorTextSecondary: "#697586",
          colorBorder: "#dce2e8",
          colorBgLayout: "#f3f5f7",
          borderRadius: 6,
          controlHeight: 42,
          fontFamily:
            'Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
        },
        components: {
          Card: { headerBg: "#ffffff" },
          Button: { fontWeight: 600 },
          Form: { itemMarginBottom: 20 },
        },
      }}
    >
      <div className="app-shell">
        <header className="site-header">
          <div className="header-inner">
            <a className="brand" href="/" aria-label="RoadZilla home">
              <span className="brand-mark">
                <TruckOutlined />
              </span>
              <span>RoadZilla</span>
            </a>
          </div>
        </header>

        <main className="page-content">
          {submittedTrip ? (
            <Suspense
              fallback={<Alert type="info" message="Loading route map…" />}
            >
              <RouteResults
                trip={submittedTrip as TripValues}
                onBack={() => setSubmittedTrip(null)}
              />
            </Suspense>
          ) : (
            <>
              <div className="page-heading">
                <div>
                  <Text className="eyebrow">TRIP PLANNING / NEW TRIP</Text>
                  <Title level={1}>Plan a truck route</Title>
                  <Paragraph className="page-intro">
                    Set up your journey to compare route conditions, weather
                    exposure, and estimated travel time.
                  </Paragraph>
                </div>
              </div>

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
                    onFinish={handleSubmit}
                    onValuesChange={() => setSubmittedTrip(null)}
                  >
                    <div className="location-fields">
                      <Form.Item
                        label="Origin"
                        name="origin"
                        rules={[
                          {
                            required: true,
                            whitespace: true,
                            message: "Enter the pickup location.",
                          },
                        ]}
                      >
                        <LocationAutocomplete
                          placeholder="Search city, region, or postal code"
                          onLocationChange={(value, selected) =>
                            updateLocationSelection("origin", value, selected)
                          }
                        />
                      </Form.Item>
                      <Button
                        className="swap-button"
                        type="default"
                        aria-label="Swap origin and destination"
                        icon={<SwapOutlined />}
                        onClick={swapLocations}
                      />
                      <Form.Item
                        label="Destination"
                        name="destination"
                        dependencies={["origin"]}
                        rules={[
                          {
                            required: true,
                            whitespace: true,
                            message: "Enter the delivery location.",
                          },
                          ({ getFieldValue }) => ({
                            validator(_, value) {
                              const origin = String(
                                getFieldValue("origin") ?? "",
                              )
                                .trim()
                                .toLowerCase();
                              const destination = String(value ?? "")
                                .trim()
                                .toLowerCase();
                              if (
                                !destination ||
                                !origin ||
                                destination !== origin
                              )
                                return Promise.resolve();
                              return Promise.reject(
                                new Error(
                                  "Origin and destination must be different.",
                                ),
                              );
                            },
                          }),
                        ]}
                      >
                        <LocationAutocomplete
                          placeholder="Search city, region, or postal code"
                          onLocationChange={(value, selected) =>
                            updateLocationSelection("destination", value, selected)
                          }
                        />
                      </Form.Item>
                    </div>

                    <Divider className="form-divider" />
                    <div className="settings-fields departure-fields">
                      <Form.Item
                        label="Departure date"
                        name="departureDate"
                        rules={[
                          {
                            required: true,
                            message: "Choose a departure date.",
                          },
                        ]}
                      >
                        <DatePicker
                          className="full-width"
                          format="MMM D, YYYY"
                          placeholder="Select date"
                        />
                      </Form.Item>
                      <Form.Item
                        label="Departure time"
                        name="departureTime"
                        rules={[
                          {
                            required: true,
                            message: "Choose a departure time.",
                          },
                        ]}
                      >
                        <Input
                          className="full-width native-time-input"
                          type="time"
                          step={900}
                          aria-label="Departure time"
                          onClick={(event) => event.currentTarget.showPicker()}
                        />
                      </Form.Item>
                    </div>

                    <div className="settings-fields">
                      <Form.Item
                        label="Cargo weight"
                        name="loadWeight"
                        extra="Weight of the cargo being carried"
                        rules={[
                          {
                            required: true,
                            message: "Enter the cargo weight.",
                          },
                          {
                            type: "number",
                            min: 1,
                            message: "Weight must be greater than zero.",
                          },
                        ]}
                      >
                        <InputNumber
                          className="full-width"
                          min={1}
                          max={100000}
                          step={500}
                          placeholder="Enter weight"
                          addonAfter="lb"
                        />
                      </Form.Item>
                      <Form.Item
                        label="Weather checkpoint spacing"
                        name="checkpointMiles"
                        extra="How often to check conditions"
                        rules={[
                          {
                            required: true,
                            message: "Choose a checkpoint interval.",
                          },
                        ]}
                      >
                        <Select
                          suffixIcon={<FieldTimeOutlined />}
                          options={[
                            { value: 10, label: "Every 10 miles" },
                            { value: 25, label: "Every 25 miles" },
                            { value: 50, label: "Every 50 miles" },
                          ]}
                        />
                      </Form.Item>
                    </div>

                    {locationError && (
                      <Alert
                        className="location-error"
                        type="error"
                        showIcon
                        message={locationError}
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
                        : "View demo route options"}{" "}
                      {!geocoding && <span className="button-arrow">→</span>}
                    </Button>
                  </Form>
                </Card>
              </div>
              <Alert
                className="risk-note"
                type="info"
                showIcon
                message={
                  <span>
                    Location search by{" "}
                    <a
                      href="https://open-meteo.com/en/docs/geocoding-api"
                      target="_blank"
                      rel="noreferrer"
                    >
                      Open-Meteo
                    </a>
                    , with location data based on{" "}
                    <a
                      href="https://www.geonames.org/"
                      target="_blank"
                      rel="noreferrer"
                    >
                      GeoNames
                    </a>
                    . Route lines, distances, checkpoints, and weather remain
                    illustrative demo data, not navigation or forecasts.
                  </span>
                }
              />
            </>
          )}
        </main>

        <footer className="site-footer">
          <div className="footer-inner">
            <span>RoadZilla</span>
            <span>Route planning for professional drivers</span>
          </div>
        </footer>
      </div>
    </ConfigProvider>
  );
}

export default App;
