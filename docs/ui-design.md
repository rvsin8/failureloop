# UI refinement — November 8, 2026

The workbench now uses a consistent Material-inspired design system: light tonal surfaces, an evergreen action color, a dark image canvas, readable typography, restrained borders, and shared spacing and shape tokens. A persistent dark theme uses the same semantic color roles. This is an independent implementation; no Google affiliation or certification is implied.

The navigation adapts from a desktop drawer to a tablet rail and a phone bottom bar. Screen titles name the task directly. Configuration setup, regression verdict, and supporting counts form separate visual groups. The evidence viewer adds fit and zoom controls with a scrollable enlarged image. Class filtering changes the drawn boxes without turning filtered-out predictions into false misses. Empty finding filters include a clear recovery action.

Keyboard support includes a skip link, visible focus, current-page semantics, pressed-state semantics, dialog focus containment, Escape dismissal, and focus restoration. Mobile action controls generally use at least 48-pixel targets; the compact navigation was measured at 65 × 64 CSS pixels per destination. Review keyboard shortcuts remain available. Reduced-motion preferences are respected. Theme preferences are applied before first paint and update the browser theme color.

Validation: production TypeScript/Vite build and all 9 evaluator tests passed. Live browser checks covered dark/light switching, working 150% image zoom and fit, class/failure filtering with a recoverable empty state, help-dialog keyboard containment and Escape, and all four principal screens at 340 CSS pixels with no horizontal document overflow. The desktop layout was inspected at approximately 1348 pixels. Compact tests used browser zoom rather than physical mobile hardware. No comprehensive screen-reader or WCAG conformance audit has been performed.

Primary reference: https://m3.material.io/foundations/ . Touch-target reference: https://support.google.com/accessibility/android/answer/7101858 . Default small body text uses contrast of at least 4.5:1 on its intended surface in the checked semantic pairs.
