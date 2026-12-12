# AstroCast Astronomy Data

## Purpose

This document records what astronomy data AstroCast needs, where it comes from, how the source was checked, and who it credits. It was written on Week 6 Day 1, before any astronomy code. Day 2 builds the darkness and Moon calculations from it.

## Minimum Data Set

| Item | Definition | Used for |
| ---- | ---------- | -------- |
| Location timezone | The IANA name Open-Meteo geocoding returns, such as `America/Denver`. Already stored on `locations` and `journal_entries`. Converted with Python's `zoneinfo`, which reads the `tzdata` package on Windows. Never a fixed UTC offset. | Showing every time in the place's own clock time |
| Sunset and sunrise | The centre of the Sun is 50 arcminutes below a flat, sea-level horizon: 16′ for its radius plus 34′ for atmospheric refraction. This is the standard definition, and the one USNO uses. | When the evening starts; shown to the user |
| Astronomical twilight | The Sun is between 12° and 18° below the horizon. Its evening end is when full darkness starts, and its morning start is when full darkness ends. | The darkness window, which replaces the fixed 18:00 night |
| Darkness window | The Sun is more than 18° below the horizon. Faint galaxies and nebulae need this. | Observing night, deep-sky scoring (Day 3) |
| Moonrise and moonset | The Moon's top edge is 34′ below the horizon. | Whether the Moon is up during darkness |
| Moon illumination | The fraction of the Moon's disc that is lit, from 0 to 1, as seen from the place, at a stated moment. | Moonlight penalty (Day 3) |
| Moon phase | The Moon–Sun angle along the ecliptic, from 0° (new) through 180° (full) to 360°. The phase name comes from this angle. | Phase name, waxing or waning |

Latitude and longitude come from the same geocoding result. Elevation is not used: AstroCast assumes a flat, sea-level horizon with no terrain or buildings.

USNO's daily illumination figure is the value at local noon (see Verification). AstroCast will show illumination for a moment in the night, so its figure can differ from a printed daily table by a few percent. That is expected, not an error.

## Rules Day 2 Must Follow

Each rule below comes from a real case found while checking the source.

1. **A night is one span from evening to morning, not a calendar date.** In Edinburgh, full darkness on the night of 3–4 May 2026 runs from 23:48 to 00:31, so one dark spell belongs to two dates. USNO's table shows 4 May with a morning time and no evening time, and 8 August with an evening time (23:57) and no morning time. A model built on calendar dates loses or splits these nights.
2. **Some nights never get fully dark.** Edinburgh has no astronomical darkness from the night of 4–5 May to the night of 7–8 August 2026. Its darkest point on 21 June is nautical twilight. The response must say there is no full darkness, not invent a window, and deep-sky scores must account for it.
3. **Sunrise and sunset can be missing while darkness still exists.** On 12 December 2026 in Tromsø the Sun never rises, but full darkness runs from 16:55 that evening to 06:21 the next morning. Sunset, sunrise, and the darkness window are separate, independently nullable fields.
4. **A date can have no moonrise or no moonset.** This happens about once a month everywhere. Denver has no moonrise on 1 or 30 December 2026, and in Tromsø on 12 December the Moon never rises. Whether the Moon is up during darkness must come from its altitude, not from pairing a rise with a set.
5. **Clock changes change the night's length on the clock.** In Denver, darkness on 13–14 March 2027 runs from 19:34 MST to 05:43 MDT. The clocks show 10 h 9 min, but the night is 9 h 9 min long. Calculate in UTC with timezone-aware datetimes, and convert to local time only for display.
6. **Fixed offsets are wrong half the year.** USNO's tables use standard time. Sydney in December is UTC+11, not +10, and Edinburgh in June is UTC+1, not +0.
7. **Keep exact instants; round only for display.** Denver's moonset on the night of 16–17 December 2026 is at 23:59:41 on the 16th. USNO prints it as 00:00 on the 17th. Rounding first would move the event to the wrong date.
8. **Open question for Day 2.** Open-Meteo returns hourly weather as local times with no UTC offset. Before lining astronomy up with weather hours, Day 2 must check how Open-Meteo labels the repeated or missing hour on a clock-change night.

## Audit of `astronomy_service.py`

What exists:

* `services/astronomy_service.py` only fetches NASA's Astronomy Picture of the Day for `GET /apod`. Since Week 5 it logs the exception type and status, never the exception text, because the request URL contains the NASA key.
* Nothing in the backend calculates a sky position. Before Day 1, no astronomy library was installed; only `pytz` and `tzdata` were.
* No frontend code calls `/apod`.
* The observing night is a fixed window: 18:00 local for twelve hourly readings (`OBSERVING_NIGHT_START_HOUR` and `OBSERVING_NIGHT_HOURS` in `weather_service.py`). The headline hour is a fixed 22:00 (`select_tonight_forecast`). Both ignore the season and latitude, and the backlog records that a late-evening search can show hours that have already passed.
* The score uses weather only. `SCORING_VERSION` is `"weather-1"`, and the observation journal filters accuracy by it, so Day 3 must change it when Moon or darkness enters the score.

Decision:

* The APOD code stays as it is. Week 6 does not need it.
* The new calculations go in their own service module on Day 2, not in `astronomy_service.py`. APOD is an HTTP client for outside content. The new code is pure calculation with no network, and keeping it separate keeps it easy to test.

## Options Considered

| Option | What it offers | Decision |
| ------ | -------------- | -------- |
| Skyfield 1.55 with JPL DE421 | Sun, Moon, and planet positions computed locally from JPL data. Twilight, rise and set, Moon phase, and illuminated fraction. | **Chosen** |
| Astral 3.2 (Apache-2.0) | Sunrise, sunset, twilight, moonrise and moonset, and a Moon phase number. Pure Python with no data file. | Not chosen. Rougher Moon figures and no planet positions, so Day 5 could not recommend planets from real calculations. |
| PyEphem 4.2.1 (MIT) | Capable, older C-based library. | Not chosen. Same author as Skyfield, which is his current library. |
| USNO Astronomical Applications API | Official one-day Sun and Moon data. | Not used at runtime. The one-day endpoint gives civil twilight only, not astronomical, and it would add a network dependency that can fail. Used instead as the independent reference for checking Skyfield. |
| Open-Meteo daily variables | Sunrise, sunset, and daylight duration, from a service AstroCast already calls. | Not enough. It has no twilight. |

## Why Skyfield and DE421

* **Computed locally.** There is no new network call, no new outage mode, and the same input always gives the same output, so tests can pin exact results.
* **Checked.** All 26 event times match USNO to the minute, and both sources agree on the 6 events that never happen (see Verification).
* **Covers the whole week.** Twilight (`almanac.dark_twilight_day`), rise and set (`almanac.find_risings` and `almanac.find_settings`, added in Skyfield 1.47), Moon phase (`almanac.moon_phase`), and illuminated fraction (`fraction_illuminated(sun)` on an observed position, added in 1.42). The same ephemeris gives planet altitudes for Day 5.
* **Cost.** A 16.8 MB data file kept outside git, and NumPy, which AstroCast already installs and would keep when `requirements.txt` is trimmed.
* **Coverage.** DE421 runs from 29 July 1899 to 9 October 2053.
* **Upgrade path.** NASA's NAIF archive now files DE421 under old versions, and its main folder carries DE440s instead: about 31 MB, covering 1849 to 2150. DE421 is far more accurate than minute-level times need. Switch to DE440s if dates beyond 2053 are ever needed or the old file stops being published.

## The Ephemeris File

| Property | Value |
| -------- | ----- |
| File | `de421.bsp` |
| Size | 16,790,528 bytes |
| MD5 | `25814bb3622904d0c444c52a4051eaf7`, as published in NAIF's `a_old_versions/aa_checksums.txt` |
| Source | `https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/a_old_versions/de421.bsp` |
| Local path | `backend/data/ephemeris/de421.bsp`, ignored by git |

To fetch and verify it from the repository root on Windows:

```cmd
mkdir backend\data\ephemeris
curl -o backend\data\ephemeris\de421.bsp https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/a_old_versions/de421.bsp
certutil -hashfile backend\data\ephemeris\de421.bsp MD5
```

The last command must print `25814bb3622904d0c444c52a4051eaf7`.

Skyfield's own downloader fetches DE421 from JPL's Solar System Dynamics server (`https://ssd.jpl.nasa.gov/ftp/eph/planets/bsp/de421.bsp`). That copy is 2,048 bytes shorter, with MD5 `6110d8d2b63560680ff80b27e30065b2`, and no published checksum. Its 15 data segments are identical to NAIF's, coefficient for coefficient; NAIF's copy only adds 25 lines of description. AstroCast uses NAIF's copy because its checksum can be verified.

Requirements for Day 2 and later:

* The application never downloads the file while serving a request. It loads it from the folder and fails with a clear message if it is missing.
* Skyfield's timescale is created with `builtin=True`, which uses the leap-second and Earth-rotation tables shipped inside Skyfield, so nothing else is downloaded.
* Tests (Day 2), automated test runs (Week 7), and the Docker image (Week 8) each need the file in place. Day 2 must decide how tests get it without a network call during a test run.

## Verification

Skyfield with DE421 was compared with the US Naval Observatory (checked 12 December 2026), using USNO's one-day API for Sun and Moon events and its yearly tables for astronomical twilight. The four places were chosen to exercise different cases:

* **Denver:** an ordinary mid-latitude night.
* **Sydney:** southern hemisphere, east of Greenwich.
* **Edinburgh at midsummer:** no full darkness.
* **Tromsø in December:** polar night, no sunrise, and no moonrise.

Times are in the standard-time offset USNO was asked for: Denver UTC−7, Sydney UTC+10, Edinburgh UTC+0, Tromsø UTC+1.

| Event | Denver, 12 Dec 2026 | Sydney, 12 Dec 2026 | Edinburgh, 21 Jun 2026 | Tromsø, 12 Dec 2026 |
| ----- | ------------------: | ------------------: | ---------------------: | ------------------: |
| Astronomical twilight begins | 05:35 | 02:54 | none | 06:20 |
| Civil twilight begins | 06:41 | 04:09 | 02:24 | 09:19 |
| Sunrise | 07:12 | 04:38 | 03:26 | none |
| Sunset | 16:36 | 19:00 | 21:03 | none |
| Civil twilight ends | 17:06 | 19:29 | 22:05 | 13:56 |
| Astronomical twilight ends | 18:13 | 20:44 | none | 16:55 |
| Moonrise | 10:05 | 06:53 | 11:53 | none |
| Moonset | 19:52 | 21:36 | 23:56 | none |
| Illumination (USNO) | 12% | 8% | 46% | 10% |
| Illumination (Skyfield, local noon) | 12.3% | 8.4% | 46.5% | 10.2% |

Skyfield and USNO agree on every cell: 26 times match to the minute, and both report "none" in the same 6 places. USNO's illumination figure matches Skyfield's value at local noon in all four places. USNO's API documentation does not say which moment its figure refers to; the comparison shows it.

Further checks:

* Denver has no moonrise on 1 and 30 December 2026 in both sources.
* On 17 December, USNO lists a moonset at 00:00 and Skyfield finds none that date. They are the same event: Skyfield places it at 23:59:41 on the 16th, which USNO rounds to the next day.

These figures are the reference values for Day 2's tests.

## Attribution

| Source | Credit | Licence or terms |
| ------ | ------ | ---------------- |
| Skyfield | Brandon Rhodes, https://rhodesmill.org/skyfield/ | MIT |
| jplephem and sgp4 | Brandon Rhodes; installed with Skyfield | MIT |
| JPL DE421 ephemeris | NASA Jet Propulsion Laboratory, Solar System Dynamics Group. Folkner et al., "The Planetary and Lunar Ephemeris DE 421", IPN Progress Report 42-178, 2009; released under JPL IOM 343R-08-002, 13 February 2008. Distributed by NAIF. | No licence terms are stated on JPL's ephemeris page. AstroCast credits JPL and cites the report. |
| US Naval Observatory, Astronomical Applications Department | Reference data used to check the calculations. Not called by AstroCast at runtime. | No usage terms are stated on the API page. |

When Moon and darkness figures reach the interface (Day 7), the README's external data sources and the Learn page's data sources should credit Skyfield and JPL beside Open-Meteo and NOAA.

## Limits

* AstroCast assumes a flat, sea-level horizon. Hills, buildings, and trees can hide the Sun, Moon, or a target that the calculation counts as up.
* Refraction uses the standard atmosphere, so rise and set times near the horizon can be off by a minute or two in unusual weather.
* AstroCast does not know local light pollution. Darkness here means the Sun's position, not how dark the sky looks from a city.
* DE421 gives the Sun, Moon, and planets. Stars, galaxies, and nebulae need a catalogue AstroCast does not have, so Day 5 recommends target categories for them, not specific objects.
