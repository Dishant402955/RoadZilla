import { useEffect, useRef, useState } from "react";
import { AutoComplete, Spin } from "antd";
import type { GeocodedLocation } from "./geocoding";
import { suggestLocations } from "./geocoding";

type LocationAutocompleteProps = {
  value?: string;
  onChange?: (value: string) => void;
  onLocationChange?: (value: string, selected?: GeocodedLocation) => void;
  placeholder: string;
};

export function LocationAutocomplete({
  value = "",
  onChange,
  onLocationChange,
  placeholder,
}: LocationAutocompleteProps) {
  const [options, setOptions] = useState<GeocodedLocation[]>([]);
  const [loading, setLoading] = useState(false);
  const [searchError, setSearchError] = useState(false);
  const requestRef = useRef<AbortController | null>(null);
  const queryRef = useRef(value);

  useEffect(() => {
    queryRef.current = value;
    requestRef.current?.abort();
    if (value.trim().length < 2) return;

    const controller = new AbortController();
    requestRef.current = controller;
    const timer = window.setTimeout(async () => {
      try {
        const matches = await suggestLocations(value, controller.signal);
        if (!controller.signal.aborted && queryRef.current === value) {
          setOptions(matches);
        }
      } catch {
        if (!controller.signal.aborted && queryRef.current === value) {
          setOptions([]);
          setSearchError(true);
        }
      } finally {
        if (!controller.signal.aborted && queryRef.current === value) {
          setLoading(false);
        }
      }
    }, 350);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [value]);

  useEffect(
    () => () => {
      requestRef.current?.abort();
    },
    [],
  );

  const uniqueLocations = new Map<string, GeocodedLocation>();
  options
    .filter((location) => location.query === value.trim())
    .forEach((location) => {
      if (!uniqueLocations.has(location.name)) uniqueLocations.set(location.name, location);
    });

  const autoCompleteOptions = Array.from(uniqueLocations.values()).map((location) => ({
      value: location.name,
      label: (
        <div className="location-option">
          <span className="location-option-name">{location.name}</span>
          <span className="location-option-coordinates">
            {location.latitude.toFixed(3)}, {location.longitude.toFixed(3)}
          </span>
        </div>
      ),
    }));

  return (
    <AutoComplete
      className="full-width location-autocomplete"
      value={value}
      options={autoCompleteOptions}
      placeholder={placeholder}
      allowClear
      filterOption={false}
      notFoundContent={
        loading ? (
          <span className="location-search-status">
            <Spin size="small" /> Searching places…
          </span>
        ) : value.trim().length < 2 ? (
          "Type at least 2 characters"
        ) : searchError ? (
          "Location search unavailable. You can still enter a place and submit."
        ) : (
          "No matching places found"
        )
      }
      onChange={(nextValue) => {
        setSearchError(false);
        setLoading(nextValue.trim().length >= 2);
        if (nextValue.trim().length < 2) setOptions([]);
        onChange?.(nextValue);
        onLocationChange?.(nextValue);
      }}
      onSelect={(selectedValue) => {
        const selected = options.find(
          (location) => location.name === selectedValue,
        );
        if (selected) {
          setSearchError(false);
          setLoading(false);
          onChange?.(selected.name);
          onLocationChange?.(selected.name, selected);
        }
      }}
      onClear={() => {
        onChange?.("");
        onLocationChange?.("");
      }}
      popupMatchSelectWidth={true}
      styles={{
        popup: {
          root: {
            maxHeight: 300,
          },
        },
      }}
    />
  );
}
