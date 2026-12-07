import { lazy, Suspense, useCallback, useState } from "react";
import type { TripValues } from "./RouteResults";
import { geocodeLocation, type GeocodedLocation } from "./geocoding";
import { LocationAutocomplete } from "./LocationAutocomplete";
const RouteResults = lazy(() => import("./RouteResults"));
import {
  EnvironmentOutlined,
  FieldTimeOutlined,
  SwapOutlined,
  TruckOutlined,
  HistoryOutlined,
  DeleteOutlined,
  FolderOpenOutlined,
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
  Space,
  Typography,
  Popconfirm,
  message,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { deleteAnalysis, listSavedAnalyses, saveAnalysis, type SavedAnalysis } from "./tripHistory";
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
  const [savedAnalysis, setSavedAnalysis] = useState<SavedAnalysis | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [savedAnalyses, setSavedAnalyses] = useState<SavedAnalysis[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const [activeAnalysisId, setActiveAnalysisId] = useState("");

  const refreshHistory = useCallback(async () => {
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      setSavedAnalyses(await listSavedAnalyses());
    } catch {
      setHistoryError("Browser storage is unavailable. Check storage permissions or available space.");
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  const persistAnalysis = useCallback(async (id: string, record: Omit<SavedAnalysis, "id" | "savedAt">) => {
    await saveAnalysis({ ...record, id, savedAt: Date.now() });
    await refreshHistory();
  }, [refreshHistory]);

  async function removeAnalysis(id: string) {
    try {
      await deleteAnalysis(id);
      await refreshHistory();
      message.success("Saved analysis deleted.");
    } catch {
      message.error("Could not delete this saved analysis.");
    }
  }

  function openAnalysis(record: SavedAnalysis) {
    setSubmittedTrip({
      ...record.trip,
      departureDate: dayjs(record.trip.departureDate),
    });
    setSavedAnalysis(record);
    setActiveAnalysisId(record.id);
    setShowHistory(false);
  }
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
    setSavedAnalysis(null);
    setShowHistory(false);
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
      setSavedAnalysis(null);
      setActiveAnalysisId(crypto.randomUUID());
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
    setSavedAnalysis(null);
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
          {showHistory ? (
            <section className="saved-history-page">
              <div className="results-heading">
                <Button type="text" icon={<EnvironmentOutlined />} onClick={() => setShowHistory(false)}>Back to planner</Button>
                <Title level={1}>Recent analyses</Title>
                <Text type="secondary">Saved only in this browser</Text>
              </div>
              {historyError && <Alert type="error" showIcon title={historyError} />}
              {historyLoading ? (
                <Alert type="info" title="Loading saved analyses…" />
              ) : savedAnalyses.length === 0 ? (
                <Card className="saved-analysis-empty">
                  <Title level={4}>No saved analyses yet</Title>
                  <Text type="secondary">Completed route analyses are saved automatically and kept here for later.</Text>
                </Card>
              ) : (
                <div className="saved-analysis-list">
                  {savedAnalyses.map((record) => (
                    <Card key={record.id} className="saved-analysis-card">
                      <div className="saved-analysis-details">
                        <Text strong>{record.trip.origin} → {record.trip.destination}</Text>
                        <Text type="secondary">{dayjs(record.trip.departureDate).format("MMM D, YYYY")} · {record.trip.departureTime} · {record.trip.loadWeight.toLocaleString()} lb cargo</Text>
                        <Text type="secondary">Saved {dayjs(record.savedAt).format("MMM D, YYYY h:mm A")} · {record.routes.length} route options</Text>
                      </div>
                      <Space wrap>
                        <Button type="primary" icon={<FolderOpenOutlined />} onClick={() => openAnalysis(record)}>Open</Button>
                        <Popconfirm title="Delete this saved analysis?" description="This only removes the copy stored in this browser." okText="Delete" okButtonProps={{ danger: true }} onConfirm={() => void removeAnalysis(record.id)}>
                          <Button danger icon={<DeleteOutlined />}>Delete</Button>
                        </Popconfirm>
                      </Space>
                    </Card>
                  ))}
                </div>
              )}
            </section>
          ) : submittedTrip ? (
            <Suspense
              fallback={<Alert type="info" title="Loading route map…" />}
            >
              <RouteResults
                trip={submittedTrip as TripValues}
                onBack={() => {
                  setSubmittedTrip(null);
                  if (savedAnalysis) setShowHistory(true);
                  setSavedAnalysis(null);
                }}
                savedAnalysis={savedAnalysis}
                analysisId={activeAnalysisId}
                onAutoSave={persistAnalysis}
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

              <div className="planner-history-action">
                <Button icon={<HistoryOutlined />} onClick={() => { setShowHistory(true); void refreshHistory(); }}>
                  Recent analyses{savedAnalyses.length ? ` (${savedAnalyses.length})` : ""}
                </Button>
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
                        extra="Weight of the cargo being carried"
                      >
                        <Space.Compact className="full-width">
                          <Form.Item
                            name="loadWeight"
                            noStyle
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
                              style={{ width: "100%" }}
                            />
                          </Form.Item>
                          <Input value="lb" readOnly aria-label="Weight unit" style={{ width: 56 }} />
                        </Space.Compact>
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
                          suffix={<FieldTimeOutlined />}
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
