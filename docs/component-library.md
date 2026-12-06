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
- AutoComplete for origin and destination suggestions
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
