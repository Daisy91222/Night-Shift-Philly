# Website

To be decided: Quarto or Vite.

- The course rubric's writing item asks for a *Multi-page Quarto site*. If we switch to Vite, confirm with the instructor first.
- Both draw on the same sources: figures and numbers come from the outputs of `notebooks/`, and interactive map data comes from `data/web/`.
- Quarto: can render `notebooks/*.ipynb` directly into pages (one page each for data collection, analysis, visualization and results).
- Vite: the notebooks export GeoJSON / JSON to `data/web/`, and the front end only reads those files.
