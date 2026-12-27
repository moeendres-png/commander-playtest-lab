"""Read-only repositories for canonical project data.

Domain and workflow code may depend on this package. Public tool adapters must not be a data
source for domain services.
"""

from .candidates import inventory_rows, load_current_optimization_availability

__all__ = ["inventory_rows", "load_current_optimization_availability"]
