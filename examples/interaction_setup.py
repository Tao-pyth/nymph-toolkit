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
from nymph_toolkit.contracts.japanese_review import COGNITION_REVIEW_CONTRACT, TEACHER_REVIEW_CONTRACT
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT
from nymph_toolkit.contracts.teacher_input import TEACHER_INPUT_CONTRACT
from nymph_toolkit.contracts.text_dialogue import COGNITION_DIALOGUE_CONTRACT, TEXT_DIALOGUE_CONTRACT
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
             enable_teacher=False, web_from_zip=False, enable_text=True, text_from_zip=False,
             observation_predicates=None, dialogue_predicates=None, enable_review=False):
    """Build an unstarted example group using the chosen placements and storage root.

    enable_teacher adds the Japanese DB and teacher contract together. Supplying
    observation_predicates enables observations and comparisons. dialogue_predicates
    enables turn-based dialogue. enable_review adds explicit teacher decisions
    alongside the Japanese vocabulary in the same Cognition.
    Core validates the registrations and settings at startup. Use an absolute
    writable root owned by the caller.
    """
    if observation_predicates is not None and dialogue_predicates is not None and observation_predicates != dialogue_predicates:
        raise ValueError("One Cognition provider requires the same predicate definitions for both capabilities")
    predicates = dialogue_predicates if dialogue_predicates is not None else observation_predicates
    if predicates is not None or enable_review:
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
    if predicates is not None:
        # Core checks the advertised operations against what each factory
        # provides. Enable the optional contracts and their settings together.
        cognition_contracts += (COGNITION_STRUCTURE_CONTRACT,)
        cognition_config["japanese_predicates"] = predicates
    if observation_predicates is not None:
        cognition_contracts += (COGNITION_OBSERVATION_ALIGNMENT_CONTRACT,)
        cognition_config["enable_observation_alignment"] = True
    if dialogue_predicates is not None:
        cognition_contracts += (COGNITION_DIALOGUE_CONTRACT,)
        cognition_config["enable_japanese_dialogue"] = True
    if enable_review:
        cognition_contracts += (COGNITION_REVIEW_CONTRACT,)
        cognition_config["enable_japanese_review"] = True
    definitions = [
        ("memory", ModuleKind.SUBSYSTEM, (), (MEMORY_CONTRACT,), "nymph_toolkit.subsystems.memory", {"path":str(root/"memory.db")}, storage),
        ("cognition", ModuleKind.SUBSYSTEM, ("memory",), cognition_contracts,
         "nymph_toolkit.subsystems.cognition", cognition_config, storage),
    ]
    if enable_text and not text_from_zip:
        definitions.append(
            ("text", ModuleKind.ADAPTER, ("memory", "cognition"), (TEXT_INTERACTION_CONTRACT,),
             "nymph_toolkit_text_interaction", {"memory_module_id": "memory", "cognition_module_id": "cognition"}, inputs)
        )
    if allowed_origins is not None:
        definitions.append(("web",ModuleKind.ADAPTER,("memory",),(WEB_CONTRACT,),"nymph_toolkit_web",
                            {"memory_module_id":"memory","allowed_origins":allowed_origins},inputs))
    if enable_teacher:
        definitions.append(("teacher", ModuleKind.ADAPTER, ("cognition",), (TEACHER_INPUT_CONTRACT,),
                            "nymph_toolkit.adapters.teacher_input", {"cognition_module_id": "cognition"}, inputs))
    for name, kind, depends, contracts, module, config, placement in definitions:
        version = "1.13.0" if enable_teacher and name in ("cognition", "teacher") else "1.4.0"
        if name == "cognition" and observation_predicates is not None:
            version = "1.14.0"
        if name == "cognition" and dialogue_predicates is not None:
            version = "1.15.0"
        if name == "cognition" and enable_review:
            version = "1.16.0"
        group.register_module(ModuleSpec(name,kind,depends),ModuleAdvertisement(name,version,contracts),
                              module+":factory",config,placement)
    dependencies = ("text",) if enable_text else ()
    if allowed_origins is not None or web_from_zip:
        dependencies += ("web",)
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
    if dialogue_predicates is not None:
        group.register_module(
            ModuleSpec("dialogue", ModuleKind.ADAPTER, ("cognition",)),
            ModuleAdvertisement("dialogue", "1.15.0", (TEXT_DIALOGUE_CONTRACT,)),
            "nymph_toolkit.adapters.text_dialogue:factory", {"cognition_module_id": "cognition"}, inputs,
        )
        dependencies += ("dialogue",)
    if enable_review:
        group.register_module(
            ModuleSpec("review", ModuleKind.ADAPTER, ("cognition",)),
            ModuleAdvertisement("review", "1.16.0", (TEACHER_REVIEW_CONTRACT,)),
            "nymph_toolkit.adapters.teacher_input:review_factory", {"cognition_module_id": "cognition"}, inputs,
        )
        dependencies += ("review",)
    group.register_module(ModuleSpec("requester",ModuleKind.SUBSYSTEM,dependencies),ModuleAdvertisement("requester","example-1",()),
                          __name__+":requester_factory",{},Placement.LOCAL)
    return group
