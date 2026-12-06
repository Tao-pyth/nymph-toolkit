"""ZIP intake and declarations for user-selected NTK adapters."""

# SPDX-License-Identifier: Apache-2.0
from ._archive import AdapterArchiveError, AdapterCatalog, AdapterPackage
from ._manifest import AdapterManifest, Environment
from ._plan import AdapterPlan, AdapterPlanError, PlannedAdapter, plan_configuration
from ._runtime import ComposedRuntime, start_configuration
from ._updates import AdapterUpdate, prepare_updates

__all__ = [
    "AdapterArchiveError", "AdapterCatalog", "AdapterManifest", "AdapterPackage", "Environment",
    "AdapterPlan", "AdapterPlanError", "PlannedAdapter", "plan_configuration",
    "ComposedRuntime", "start_configuration",
    "AdapterUpdate", "prepare_updates",
]
