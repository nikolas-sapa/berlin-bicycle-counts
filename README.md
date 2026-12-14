# Berlin Bicycle Counts · Field Evidence

A frozen, station-level evidence slip for Berlin Open-Data-Wettbewerb. Compare the change in recorded bicycle passings with the change over the same counting hours. Passings are not unique people. The comparison does not estimate traffic during missing hours.

## Local setup

1. Place the lead-authored `evidence.json` alongside `index.html`.
2. From this directory, serve the files on loopback:

   ```sh
   python3 -m http.server 8765 --bind 127.0.0.1
   ```

3. Open <http://127.0.0.1:8765/>. Opening `index.html` as a `file:` URL does not reliably allow the browser to fetch the JSON.

Plain HTML, CSS and browser JavaScript. No package installs, build step, account, external font request, or backend. Source links go to the official references when clicked. Missing or invalid evidence hides the comparison instead of falling back to demo figures.

## Input and display

`evidence.json` supplies `defaultId`, `attribution`, `sourceUrl`, `reportUrl`, and `cases`. Each case supplies `id`, `station`, `period0`, `period1`, `raw0`, `raw1`, `matched0`, `matched1`, `available0`, `available1`, `matchedHours`, `expected0`, `expected1`, `notes`, and `examples`. Each example supplies `status`, `slot`, `time0`, `time1`, `raw0`, `raw1`, `ref0`, and `ref1`. Use period labels as they should appear on screen. Source URLs are absolute HTTP(S) links.

Totals and hour counts are nonnegative integers or null if unavailable. The two `available` values describe qualifying hours, including matched hours. Both totals exclude cells flagged as missing, implausible or reconstructed in the workbook legend. An unflagged zero remains a count. Example rows show qualifying counts or reasons for exclusion when the workbook supplies a flag. Timestamps and workbook references display as supplied.

The browser does not parse workbooks, align timestamps, or produce evidence. It formats the supplied totals, displays the difference from the earlier total as a percentage, and draws coverage segments from the supplied hour counts. It suppresses percentage change if either total is missing, the earlier total is zero, or matched-hour coverage is missing or zero. Open **Evidence** for the selected comparison's examples and notes.

## Attribution and licensing

Workbook attribution and source links come from the frozen evidence. The vendored Geist Sans Latin font is from a local Fontsource copy of `@fontsource-variable/geist`; its upstream SIL Open Font License is in `GEIST-OFL.txt`.

Candidate licenses for owner review: MIT for original software and CC BY for original content. Neither is granted by this README; source workbook terms are separate. The owner handles publication and the required competition AI-use disclosure.
