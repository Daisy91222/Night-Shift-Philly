"""Panel dashboard: pick a scenario and an Owl stop; show the service area, corridors and changes.

Reads only data/processed/ and data/web/; does no computation.
Run locally: panel serve dashboard/app.py --show
Deployment to be decided: panel convert (Pyodide, on GitHub Pages) or Hugging Face Spaces; test early.
"""
import sys
from pathlib import Path

import panel as pn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

pn.extension()

scenario = pn.widgets.Select(name="Scenario", options=list(config.SCENARIOS))
stop = pn.widgets.Select(name="Owl stop", options=[])  # TODO: load from 03_owl_stops

# TODO:
# 1. Map: service area of the selected stop (nodes that choose it) and commute corridors
# 2. Metric cards: baseline vs scenario access time and poorly lit walking distance
# 3. Vulnerability: car-free commuter share next to the scenario change

pn.template.FastListTemplate(
    title="Who Keeps Philadelphia Running After Dark?",
    sidebar=[scenario, stop],
    main=[pn.pane.Markdown("TODO")],
).servable()
