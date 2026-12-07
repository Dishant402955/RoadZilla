import { Button, Form } from "antd";
import { SwapOutlined } from "@ant-design/icons";
import { LocationAutocomplete } from "./LocationAutocomplete";
import type { GeocodedLocation } from "./geocoding";

export function TripLocationFields({ onLocationChange, onSwap }: {
  onLocationChange: (field: "origin" | "destination", value: string, selected?: GeocodedLocation) => void;
  onSwap: () => void;
}) {
  return (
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
                            onLocationChange("origin", value, selected)
                          }
                        />
                      </Form.Item>
                      <Button
                        className="swap-button"
                        type="default"
                        aria-label="Swap origin and destination"
                        icon={<SwapOutlined />}
                        onClick={onSwap}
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
                            onLocationChange("destination", value, selected)
                          }
                        />
                      </Form.Item>
                    </div>
  );
}
