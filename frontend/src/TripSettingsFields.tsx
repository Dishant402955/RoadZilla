import { DatePicker, Form, Input, InputNumber, Select, Space } from "antd";
import { FieldTimeOutlined } from "@ant-design/icons";

export function TripSettingsFields() {
  return (
    <>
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
    </>
  );
}
