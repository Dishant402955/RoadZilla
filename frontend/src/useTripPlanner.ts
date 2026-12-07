import { useState } from "react";
import { Form } from "antd";
import { geocodeLocation, type GeocodedLocation } from "./geocoding";
import type { TripValues } from "./routeTypes";
import type { SavedAnalysis } from "./tripHistory";
import type { TripFormValues } from "./PlannerHome";

export function useTripPlanner({
  setSubmittedTrip, setSavedAnalysis, setActiveAnalysisId, setShowHistory,
}: {
  setSubmittedTrip: (trip: TripValues | null) => void;
  setSavedAnalysis: (record: SavedAnalysis | null) => void;
  setActiveAnalysisId: (id: string) => void;
  setShowHistory: (show: boolean) => void;
}) {
  const [form] = Form.useForm<TripFormValues>();
  const [geocoding, setGeocoding] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);
  const [selectedLocations, setSelectedLocations] = useState<{ origin: GeocodedLocation | null; destination: GeocodedLocation | null }>({ origin: null, destination: null });

  function updateLocationSelection(field: "origin" | "destination", value: string, selected?: GeocodedLocation) {
    setSelectedLocations((current) => {
      const existing = current[field];
      return { ...current, [field]: selected ?? (existing?.name === value ? existing : null) };
    });
    setLocationError(null);
  }

  async function handleSubmit(values: TripFormValues) {
    setGeocoding(true); setLocationError(null); setSubmittedTrip(null); setSavedAnalysis(null); setShowHistory(false);
    try {
      const [origin, destination] = await Promise.all([
        selectedLocations.origin?.name === values.origin ? Promise.resolve(selectedLocations.origin) : geocodeLocation(values.origin),
        selectedLocations.destination?.name === values.destination ? Promise.resolve(selectedLocations.destination) : geocodeLocation(values.destination),
      ]);
      if (Math.abs(origin.latitude - destination.latitude) < 0.00001 && Math.abs(origin.longitude - destination.longitude) < 0.00001) {
        setLocationError("Origin and destination resolve to the same place. Enter a more specific destination.");
        return;
      }
      setSavedAnalysis(null); setActiveAnalysisId(crypto.randomUUID());
      setSubmittedTrip({ ...values, originLocation: origin, destinationLocation: destination });
    } catch (error) {
      setLocationError(error instanceof Error ? error.message : "Location search failed. Try again.");
    } finally { setGeocoding(false); }
  }

  function swapLocations() {
    const origin = form.getFieldValue("origin"), destination = form.getFieldValue("destination");
    form.setFieldsValue({ origin: destination, destination: origin });
    setSelectedLocations((current) => ({ origin: current.destination, destination: current.origin }));
    setSubmittedTrip(null); setSavedAnalysis(null);
  }

  return { form, geocoding, locationError, handleSubmit, updateLocationSelection, swapLocations };
}
