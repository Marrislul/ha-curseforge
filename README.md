# CurseForge Downloads for Home Assistant

Shows the download numbers of CurseForge projects as sensors. Enter one of these:

- the link to a project, like `https://www.curseforge.com/wow/addons/masque`
- a project ID, like `13592`
- the name of a user, or the link to their page

A user gets one sensor per project and one for the sum of all projects. No API key is needed.

## Installation

**Marketplace (Home Assistant 2026.11 or newer):** open the Marketplace, choose *Add from link*, enter the link to this repository, then install *CurseForge Downloads*.

**HACS (older versions):** open the menu at the top right, choose *Custom repositories*, add the link to this repository with the type *Integration*, then install *CurseForge Downloads*.

**By hand:** copy `custom_components/curseforge_downloads` into the `custom_components` folder of your Home Assistant configuration.

Restart Home Assistant, then go to *Settings > Devices & services > Add integration* and search for *CurseForge Downloads*.

If the icon is missing afterwards, reload the page once or twice: the browser keeps the placeholder from before the installation for a while.

## A project is missing

Press *Search for new projects* on the user's device page. It adds all missing projects and shows a notification with the result. The integration never searches on its own. If you want that, let an automation press the button.

The search only covers games the user already has a tracked project for. If a project is still missing, add it by link or ID in the options of the integration (the gear icon).

If a user is not found although the name is right, enter the link to one of their projects first, then try the name again.

## Where does the data come from?

The numbers come from [cfwidget.com](https://cfwidget.com). It only lists projects of a user that somebody has asked it for before, so the search for new projects uses `api.curse.tools`. Both are free services that are not run by CurseForge.

cfwidget.com gets new numbers from CurseForge once per hour at most. The integration asks every 65 minutes.

## Downloads per day

The sensors keep long-term statistics, so a statistics graph can show the change per day:

```yaml
type: statistics-graph
title: Downloads per day
chart_type: bar
period: day
days_to_show: 30
stat_types:
  - change
entities:
  - sensor.YOUR_NAME_total_downloads
```

When a project is added later, all of its downloads so far count for that day in the sum.

## Tests

```
pip install -r requirements_test.txt
pytest
```

On Windows, set `PYTHONPATH` to `tests/windows_stubs` first, because Home Assistant itself does not run there.

This project is not affiliated with CurseForge or Overwolf.
