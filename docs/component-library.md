# Frontend Component Library

## Standard

RoadZilla uses **Ant Design (antd)** as its React component library. Use Ant Design components for common interface elements rather than creating custom controls from scratch.

Installed packages:

- antd: UI components and theming
- @ant-design/icons: icons used with Ant Design
- dayjs: date/time values used by Ant Design pickers

## Current usage

The trip-planning screen uses:

- ConfigProvider for global theme tokens and component-level overrides
- Typography for page titles, supporting text, and labels
- Card for the journey-details surface
- Form and Form.Item for validation and field layout
- Input for origin and destination queries, resolved through Open-Meteo geocoding on submit
- Input and InputNumber for time and numeric fields
- DatePicker for departure date
- Select for checkpoint interval
- Button for submit and swap-location actions
- Alert for concise confirmation and safety information
- Divider for separating sections

## Design conventions

- Keep the visual style practical and readable, suitable for a logistics workspace.
- Use a light neutral page background, white surfaces, restrained navy/blue primary accents, and compact labels.
- Define shared colors, border radius, control height, typography, and component overrides in ConfigProvider rather than scattering one-off values.
- Prefer built-in Ant Design validation, accessibility attributes, and component states.
- Use @ant-design/icons for interface icons.
- Avoid decorative gradients, glowing cards, unnecessary badges, and custom controls that duplicate Ant Design.
- Keep layouts responsive; use CSS only for page composition and project-specific spacing/appearance.

## Adding components

1. Check whether Ant Design already provides the required component.
2. Use the component's documented API and configure it through ConfigProvider where possible.
3. Add custom CSS only for layout or a deliberate RoadZilla-specific adjustment.
4. Run frontend lint and production build.
5. Update this guide and the implementation checklist when the component library or conventions change.

Official references:

- Ant Design components: https://ant.design/components/overview/
- Ant Design theme customization: https://ant.design/docs/react/customize-theme/
- Ant Design icons: https://ant.design/components/icon/

## Geocoding

The frontend uses the Open-Meteo Geocoding API for city/town and postal-code lookup (not street-address geocoding). No API key is configured. Location fields provide live autocomplete after two characters, debounced by 350 ms with cancelled stale requests. Selecting a result retains its coordinates; manual text is geocoded on submit. Keep its network failures, timeouts, and no-result response visible to the user. Attribute the service to Open-Meteo and link to GeoNames for the underlying location data. Geocoding only provides place coordinates; it does not provide road routes or truck restrictions.

Reference: https://open-meteo.com/en/docs/geocoding-api

## Maps

RoadZilla uses **MapLibre GL JS** for interactive maps and OpenFreeMap's hosted style for the current prototype.

- Create and remove the map instance in a React effect; never create it during render.
- Keep the map container at a defined height and make it responsive.
- The current prototype projects route coordinates into an SVG overlay above the MapLibre basemap so route lines and checkpoints remain visible independently of WebGL style-layer ordering.
- Keep route geometry and checkpoint data in application state; redraw the overlay when the map renders, resizes, or the selected route changes.
- Use MapLibre controls for pan/zoom; SVG checkpoint dots support hover and click inspection.
- Show clear start/finish markers and directional cues for route orientation.
- Make the data status clear: mock geometry and mock weather must be labeled as illustrative, not real navigation or forecasts.
- The prototype uses OpenFreeMap's public style endpoint. Review its current terms, limits, and production suitability before deployment.

Reference: https://maplibre.org/maplibre-gl-js/docs/
