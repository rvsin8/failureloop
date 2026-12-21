# Evidence-table interface release

The Next.js inspector draws the photo, human boxes, detector layers and selected
labels through one image-to-screen transform. A/B display truly filters detector
layers. Split comparison clips A to the left of the divider and B to the right;
human labels remain dashed. Only a selected finding receives a text label.
Findings and metrics always name the detector they describe, including in split
mode. Missing prediction coverage disables split comparison.

The divider is draggable on the image or through a native keyboard range input.
Optional detents capture 0, 50 and 100 percent on pointer release. Keyboard input
remains precise rather than snapping every arrow-key step back to a detent.

Zoom is bounded from 1x to 4x. Panning, zoom anchoring and canvas geometry use CSS
pixels, with rendering capped at 2x device-pixel ratio. Double-click or modified
wheel zoom anchors at the pointer. At fit, horizontal swipes navigate images and
vertical scrolling remains native. Zoomed images support dragging and pinching;
Fit restores the full image. Pointer cancellation settles within the bounds.
Keyboard plus/minus/zero and arrow controls accompany the visible buttons.

Motion uses damped springs. Reduced motion jumps directly to target transforms
and removes momentum. Review thumbnails have native scroll snapping and select
into view. All existing dataset review, suite locking, hashes, evaluation and
export logic remain authoritative. Existing stored work is preserved.

Recursive is self-hosted with its license; the font switches between sans and
mono axes for prose and evidence identifiers. The visual palette uses warm paper,
copper controls, graphite stage and cyan/amber detector geometry.

Validation: Next.js production export and TypeScript checks pass; all 14 tests
pass, including transform inverses, cursor anchoring, pan/zoom bounds and divider
capture. The photo is bundled through Next.js rather than an unchecked root URL.
Browser automation was unstable during QA; full control-by-control browser and
physical iOS/Safari checks remain unverified.
