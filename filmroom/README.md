# The Failureloop Film Room

![Saved synthetic frame shown twice, with matches, extra predictions and a missed label marked side by side](original-frame.jpg)

*Annotated contact sheet generated from the retained PNG and decision records. This is not a browser screenshot.*

Compare a saved baseline and its comparator on the same frame while keeping both the bounding boxes and the actual evaluation decision visible. The comparison is the point: on the original bottle-and-cup fixture, A matches one object, reports two extras, and misses one label; B matches two. One source scene has six transformations. This is a **synthetic smoke test**, not a basketball integration or a measured accuracy gain.

## Open it

Requires Perl 5.32+ and its standard library. No JavaScript runtime or server is needed to use the generated replay.

```sh
perl filmroom/build.pl
open filmroom/dist/index.html   # macOS; otherwise open the file in a browser
```

The build refuses to replace an existing output directory. For another build, specify a new path: `perl filmroom/build.pl /tmp/filmroom-new`. The build checks the saved PNG hashes, evaluator rows, and annotation/prediction files against their manifest before rendering. It validates reported match/miss/extra bookkeeping, but does not independently rerun the evaluator. Treat the repository as the trusted source of the manifest.

- Pick any frame, navigate forward/backward, or hide the overlays without hiding the detection list.
- A visible frame receipt identifies exactly which retained PNG was shown.
- The existing Next/FastAPI app, rule thresholds, and data workflow are unchanged.
- Keyboard or screen reader users can skip the reel and read the same counts and detection decisions.

## Checks

```sh
perl -c filmroom/build.pl
python3 filmroom/smoke-test.py
npm ci
npx playwright install chromium
node filmroom/browser-test.cjs
```

The Playwright check expects the default `filmroom/dist` output. To supply a local Chromium installation, set `CHROMIUM` to its executable path.

### Browser verification

Checked on headless Chrome 159 for macOS at 1440, 390, and 320 CSS pixels. Verified the bundled images, counts, keyboard skip, reel/next navigation, overlay toggling, the receipt, desktop side-by-side placement, and narrow stacked layout. No errors or external network requests occurred during the check. This does not certify every browser or assistive-technology setup.

## Design references

I used the idea of stepping through a concrete state from [Roblox Studio's debugging workflow](https://create.roblox.com/docs/studio/debugging) and the idea of following an observed defect back to its saved input from [Meta's HawkEye engineering writeup](https://engineering.fb.com/2023/12/19/data-infrastructure/hawkeye-ai-debugging-meta/). The interface and renderer are original project code.
