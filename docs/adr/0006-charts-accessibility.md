# ADR 0006: charts as figures with text alternatives; Recharts' built-in accessibility layer off

- Status: accepted (2026-12-31)
- Context: WCAG 1.1.1 and the specification require that no information be conveyed by colour or
  position alone. Recharts 3 (the chart library) enables an "accessibility layer" by default.
- Decision: every chart is a `<figure>` (`ChartFrame`) with a visible title, an accessible
  summary (`role="img"` + `aria-label` naming both axes and the unit), a visible caption, a
  legend, and a collapsible data table (`<details>` "View data table") that contains every value
  and status in text. Recharts' built-in accessibility layer is switched off
  (`accessibilityLayer={false}`): it marks the SVG surface `role="application"` with a tab stop
  inside the `role="img"` figure, and it spreads `aria-label` props given to axes onto SVG
  `<line>` elements, which axe reports as prohibited ARIA usage.
- Consequences: keyboard and screen-reader users get the same information through the summary and
  the table; hover tooltips are a convenience only. The end-to-end suite runs axe-core for
  WCAG 2.2 A/AA on every route at desktop and mobile widths with zero violations, and a test
  asserts that statuses are written in the data tables.
