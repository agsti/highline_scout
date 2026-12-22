"""Use Overture river and stream extracts for Ireland's scouting grids.

The EPA bulk GeoJSON endpoint rejects unattended requests.
"""

from highliner.etls.collections.countries.overture import RIVER_CREDIT, prepare

__all__ = ["RIVER_CREDIT", "prepare"]
