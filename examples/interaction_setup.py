"""Small, explicit composition shared by v1.4 executable examples."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from datetime import timedelta

from nymph_toolkit.contracts import HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, OperatingState, Placement, Usage
from nymph_toolkit.contracts.cognition import COGNITION_CONTRACT
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_CONTRACT
from nymph_toolkit.contracts.cognition_revision import COGNITION_REVISION_CONTRACT
from nymph_toolkit.contracts.cognition_structure import COGNITION_STRUCTURE_CONTRACT
from nymph_toolkit.contracts.event_observation import (
    COGNITION_OBSERVATION_ALIGNMENT_CONTRACT, EVENT_OBSERVATION_CONTRACT, TEACHER_EVENT_ALIGNMENT_CONTRACT,
)
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT
from nymph_toolkit.contracts.teacher_input import TEACHER_INPUT_CONTRACT
from nymph_toolkit.contracts.text_interaction import TEXT_INTERACTION_CONTRACT
from nymph_toolkit.contracts.web import WEB_CONTRACT
from nymph_toolkit.core import FileStore, HybridGroup


class Requester:
    def __init__(self, context): self.context = context
    async def start(self): await self.context.core.publish_usage(Usage(OperatingState.RUNNING, True, 0, 1))
    async def run(self): await asyncio.Event().wait()
    async def stop(self): pass


def requester_factory(context, config):
    return Requester(context)


def group_at(root, *, inputs=Placement.LOCAL, storage=Placement.PROCESS, allowed_origins=None,
             enable_teacher=False, observation_predicates=None):
    """Build an unstarted example group using the chosen placements and storage root.

    enable_teacher adds the Japanese DB and teacher contract together. Supplying
    observation_predicates also enables explicit observations and comparisons.
    Core validates the registrations and settings at startup. Use an absolute
    writable root owned by the caller.
    """
    if observation_predicates is not None:
        enable_teacher = True
    store = FileStore(root/"core", root/"archive", retention=timedelta(days=1), batch_size=16, flush_interval=.05)
    group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), store)
    cognition_contracts = (COGNITION_CONTRACT, COGNITION_REVISION_CONTRACT)
    cognition_config = {
        "path": str(root / "cognition.db"), "memory_module_id": "memory", "enable_revision": True,
    }
    if enable_teacher:
        cognition_contracts += (COGNITION_JAPANESE_CONTRACT,)
        cognition_config["japanese_path"] = str(root / "japanese.db")
    if observation_predicates is not None:
        # Core checks the advertised operations against what each factory
        # provides. Enable the optional contracts and their settings together.
        cognition_contracts += (COGNITION_STRUCTURE_CONTRACT, COGNITION_OBSERVATION_ALIGNMENT_CONTRACT)
        cognition_config.update(japanese_predicates=observation_predicates, enable_observation_alignment=True)
    definitions = [
        ("memory", ModuleKind.SUBSYSTEM, (), (MEMORY_CONTRACT,), "subsystems.memory", {"path":str(root/"memory.db")}, storage),
        ("cognition", ModuleKind.SUBSYSTEM, ("memory",), cognition_contracts,
         "subsystems.cognition", cognition_config, storage),
        ("text", ModuleKind.ADAPTER, ("memory","cognition"), (TEXT_INTERACTION_CONTRACT,), "adapters.text_interaction",
         {"memory_module_id":"memory","cognition_module_id":"cognition"}, inputs),
    ]
    if allowed_origins is not None:
        definitions.append(("web",ModuleKind.ADAPTER,("memory",),(WEB_CONTRACT,),"adapters.web",
                            {"memory_module_id":"memory","allowed_origins":allowed_origins},inputs))
    if enable_teacher:
        definitions.append(("teacher", ModuleKind.ADAPTER, ("cognition",), (TEACHER_INPUT_CONTRACT,),
                            "adapters.teacher_input", {"cognition_module_id": "cognition"}, inputs))
    for name, kind, depends, contracts, module, config, placement in definitions:
        version = "1.13.0" if enable_teacher and name in ("cognition", "teacher") else "1.4.0"
        if name == "cognition" and observation_predicates is not None:
            version = "1.14.0"
        group.register_module(ModuleSpec(name,kind,depends),ModuleAdvertisement(name,version,contracts),
                              "nymph_toolkit."+module+":factory",config,placement)
    dependencies = ("text",) if allowed_origins is None else ("text", "web")
    if enable_teacher:
        dependencies += ("teacher",)
    if observation_predicates is not None:
        group.register_module(
            ModuleSpec("observations", ModuleKind.ADAPTER, ("memory",)),
            ModuleAdvertisement("observations", "1.14.0", (EVENT_OBSERVATION_CONTRACT,)),
            "nymph_toolkit.adapters.event_observation:factory", {"memory_module_id": "memory"}, inputs,
        )
        group.register_module(
            ModuleSpec("alignment", ModuleKind.ADAPTER, ("memory", "observations", "cognition")),
            ModuleAdvertisement("alignment", "1.14.0", (TEACHER_EVENT_ALIGNMENT_CONTRACT,)),
            "nymph_toolkit.adapters.teacher_input:alignment_factory",
            {"memory_module_id": "memory", "observation_module_id": "observations", "cognition_module_id": "cognition"},
            inputs,
        )
        dependencies += ("observations", "alignment")
    group.register_module(ModuleSpec("requester",ModuleKind.SUBSYSTEM,dependencies),ModuleAdvertisement("requester","example-1",()),
                          __name__+":requester_factory",{},Placement.LOCAL)
    return group
