"""Compare Berlin bicycle-counter hours without treating gaps as zero."""

import argparse
import calendar
import hashlib
import json
import posixpath
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
SOURCE = "https://daten.berlin.de/datensaetze/radzahldaten-in-berlin"
REPORT = ("https://www.berlin.de/sen/uvk/_assets/verkehr/verkehrsplanung/radverkehr/"
          "weitere-radinfrastruktur/zaehlstellen-und-fahrradbarometer/bericht_radverkehr_2025.pdf?ts=1782384027")
YEARS = (2024, 2025)
# Avoid March and October because the native timestamps have no UTC offsets.
MONTHS = (1, 2, 4, 5, 6, 7, 8, 9, 11, 12)
COLUMN = re.compile(r"[A-Z]+")


def decode(c, strings):
    v = c.findtext(f"{NS}v")
    if c.get("t") == "s":
        v = strings[int(v)]
    return v


def read_book(path):
    by_year = {}
    with ZipFile(path) as z:
        workbook = ET.fromstring(z.read("xl/workbook.xml"))
        rels = {x.get("Id"): x.get("Target") for x in
                ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        strings = ["".join(t.text or "" for t in item.iter(f"{NS}t"))
                   for item in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        sheets = {x.get("name"): rels[x.get(f"{REL}id")] for x in workbook.iter(f"{NS}sheet")}

        def sheet_path(name):
            target = sheets[name]
            return target.lstrip("/") if target.startswith("/") else posixpath.join("xl", target)

        formats = ET.fromstring(z.read("xl/styles.xml")).find(f"{NS}cellXfs")
        fills = [int(fmt.get("fillId")) for fmt in formats]
        legend_cells = {c.get("r"): c for c in ET.fromstring(z.read(sheet_path("Legende"))).iter(f"{NS}c")}
        exclusions = {
            fills[int(legend_cells[ref].get("s"))]: reason for ref, reason in (
                ("B2", "Zero or implausible (workbook flag)"),
                ("B3", "No counter data (workbook flag)"),
                ("B4", "Reconstructed (workbook flag)"),
            )
        }
        if len(exclusions) != 3 or 0 in exclusions:
            raise ValueError("Unexpected workbook legend styles")

        for year in YEARS:
            name = f"Jahresdatei {year}"
            headers, rows = {}, {}
            with z.open(sheet_path(name)) as source:
                for _, e in ET.iterparse(source, events=("end",)):
                    if e.tag != f"{NS}row":
                        continue
                    row = {COLUMN.match(c.get("r"))[0]: c for c in e.iter(f"{NS}c")}
                    if e.get("r") == "1":
                        headers = {key: decode(c, strings) for key, c in row.items() if decode(c, strings)}
                        e.clear()
                        continue
                    value = decode(row["A"], strings) if "A" in row else None
                    if value is None:
                        e.clear()
                        continue
                    try:
                        timestamp = datetime(1899, 12, 30) + timedelta(hours=round(float(value) * 24))
                    except ValueError:
                        e.clear()
                        continue
                    if timestamp.year != year or timestamp.month not in MONTHS:
                        e.clear()
                        continue
                    if timestamp in rows:
                        raise ValueError(f"Duplicate hour {timestamp}")
                    rows[timestamp] = {headers[col]: (decode(c, strings), f"{name}!{c.get('r')}",
                                                     exclusions.get(fills[int(c.get("s", "0"))]))
                                       for col, c in row.items() if col != "A" and col in headers}
                    e.clear()
            by_year[year] = (headers, rows)
    return by_year


def available(record):
    v, _, exclusion = record
    return int(v) if exclusion is None and v is not None and re.fullmatch(r"\d+", v) else None


def slots(rows, year, month, station):
    result = {}
    for day in range(1, calendar.monthrange(year, month)[1] + 1):
        for hour in range(24):
            t = datetime(year, month, day, hour)
            record = rows.get(t, {}).get(station, (None, None, None))
            result[t.weekday(), (day - 1) // 7 + 1, hour] = (t, record, available(record))
    return result


def build_case(station, month, r0, r1):
    station_name, commissioned = station.split("\n", 1)
    baseline_started_before_service = datetime.strptime(commissioned, "%d.%m.%Y") > datetime(YEARS[0], month, 1)
    a, b = (slots(rows, y, month, station) for y, rows in zip(YEARS, (r0, r1)))
    aa, bb = ({k for k, v in d.items() if v[2] is not None} for d in (a, b))
    matched = aa & bb
    v0, v1 = (sum(d[k][2] for k in keys) for d, keys in ((a, aa), (b, bb)))
    m0, m1 = (sum(d[k][2] for k in matched) for d in (a, b))
    rows = []
    for label, keys in (("Matched", matched), ("Excluded: missing or qualified", (a.keys() & b.keys()) - matched),
                        ("Excluded: no equivalent weekday occurrence", a.keys() ^ b.keys())):
        for k in sorted(keys, key=lambda k: ((a.get(k) or b[k])[0].day, k[2]))[:3]:
            old, new = [d.get(k, (None, (None, None, None), None)) for d in (a, b)]
            row_label = f"{calendar.day_name[k[0]]} #{k[1]}, {k[2]:02d}:00"
            rows.append(dict(status=label, slot=row_label,
                             time0=old[0].isoformat(" ", timespec="minutes") if old[0] else None,
                             time1=new[0].isoformat(" ", timespec="minutes") if new[0] else None,
                             raw0=old[2], raw1=new[2], ref0=old[1][1], ref1=new[1][1],
                             mark0=old[1][2], mark1=new[1][2]))
    notes = ["2025 is the latest year in this workbook; this is not live monitoring.",
             "Both comparisons exclude hours marked missing, implausible or reconstructed in the workbook legend.",
             "An hour is comparable only when both years have a qualifying count for the same nth weekday and hour.",
             "Counter readings measure passings at a location or direction, not unique riders or citywide traffic.",
             "Matched hours cannot remove the effect of weather, construction, diversion or other changes."]
    if baseline_started_before_service:
        notes.insert(0, f"The station entered service on {commissioned}, after this 2024 baseline month began.")
    return dict(id=f"{station_name}-{month}", station=station_name, period0=f"{calendar.month_name[month]} 2024",
                baselineStartedBeforeService=baseline_started_before_service,
                period1=f"{calendar.month_name[month]} 2025", raw0=v0 if aa else None,
                raw1=v1 if bb else None, matched0=m0 if matched else None, matched1=m1 if matched else None,
                available0=len(aa), available1=len(bb), matchedHours=len(matched),
                expected0=len(a), expected1=len(b), notes=notes, examples=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workbook", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    (h0, r0), (h1, r1) = read_book(args.workbook).values()
    stations = sorted((set(h0.values()) & set(h1.values())) - {h0["A"]}, key=str.casefold)
    print("Shared headings:", stations)
    print("Workbook flags:", Counter(flag for cell in (r0, r1) for row in cell.values()
                                     for _, _, flag in row.values() if flag))
    cases = [build_case(s, m, r0, r1) for s in stations for m in MONTHS]
    cases = [c for c in cases if max(c["available0"], c["available1"]) >= 48]
    if not cases:
        raise ValueError("No comparable input")

    def divergence(c):
        if (c["baselineStartedBeforeService"] or not c["raw0"] or c["raw1"] is None or
                not c["matched0"] or c["matchedHours"] < 150):
            return -1
        return abs(c["raw1"] / c["raw0"] - c["matched1"] / c["matched0"])

    default = max(cases, key=divergence)
    if divergence(default) < 0:
        raise ValueError("No valid default case with 150 matched hours")
    cases.sort(key=lambda c: (c["id"] != default["id"], c["station"], int(c["id"].rsplit("-", 1)[1])))
    print("Default:", {k: v for k, v in default.items() if k not in ("notes", "examples")})
    with args.workbook.open("rb") as source:
        sha256 = hashlib.file_digest(source, "sha256").hexdigest()
    print("Workbook SHA256:", sha256)
    output = dict(defaultId=default["id"], attribution="Berlin Senate, Radzahldaten in Berlin, dl-de-zero-2.0",
                  sourceUrl=SOURCE, reportUrl=REPORT, workbookSha256=sha256, cases=cases)
    args.output.write_text(json.dumps(output, indent=2, ensure_ascii=True) + "\n")


if __name__ == "__main__":
    main()
