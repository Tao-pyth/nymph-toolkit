"""Evidence-backed initial learning through public Core and Memory Contracts."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from nymph_toolkit._dialogue_turn import validate_turn, wait_for_turn
from nymph_toolkit._event_observation import event_values
from nymph_toolkit.contracts import (
    ConnectionNotReadyError, LinkFailure, ModuleContextProtocol, OperationFailure,
    OperatingState, OutcomeUnknown, ProtocolError, RuntimeService, TemporaryUnavailable, Usage,
)
from nymph_toolkit.contracts.cognition import COGNITION_KEY
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_KEY
from nymph_toolkit.contracts.cognition_revision import COGNITION_REVISION_KEY
from nymph_toolkit.contracts.cognition_structure import COGNITION_STRUCTURE_KEY
from nymph_toolkit.contracts.event_observation import COGNITION_OBSERVATION_ALIGNMENT_KEY
from nymph_toolkit.contracts.japanese_review import COGNITION_REVIEW_KEY
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT, MEMORY_KEY
from nymph_toolkit.contracts.runtime_slots import RuntimeSlots
from nymph_toolkit.contracts.text_dialogue import COGNITION_DIALOGUE_KEY
from ._dialogue import Dialogue, MAX_CONVERSATIONS
from ._japanese import JapaneseStore, form_query, parse_annotation
from ._model import annotations, atom, identifier, observation, query, record_fingerprint
from ._review import ReviewStore, candidate_identifier, validate_proposal
from ._store import Store
from ._structure import predicate_index

__all__ = ["factory"]


async def _settled(future):
    cancelled = False
    while not future.done():
        try:
            await asyncio.shield(future)
        except asyncio.CancelledError:
            cancelled = True
        except Exception:
            break
    if cancelled:
        if not future.cancelled():
            future.exception()
        raise asyncio.CancelledError
    return future.result()


def _validate_correction(command_id, expected_revision):
    identifier(command_id)
    if type(expected_revision) is not int or not 0 <= expected_revision <= 2**63 - 2:
        raise ValueError("expected_revision requires an integer in 0..2^63-2")


def _sqlite_paths(path):
    # SQLite owns these names even when the files do not exist between transactions.
    database = Path(path).resolve()
    return {Path(str(database) + suffix).resolve() for suffix in ("", "-journal", "-wal", "-shm")}


class _Cognition:
    def __init__(self, context, config):
        if (type(config) is not dict or not {"path", "memory_module_id"} <= set(config)
                or set(config) - {"path", "memory_module_id", "enable_revision",
                                  "japanese_path", "japanese_predicates", "enable_observation_alignment",
                                  "enable_japanese_dialogue", "enable_japanese_review"}
                or type(config.get("enable_revision", False)) is not bool
                or type(config.get("enable_observation_alignment", False)) is not bool
                or type(config.get("enable_japanese_dialogue", False)) is not bool
                or type(config.get("enable_japanese_review", False)) is not bool):
            raise ValueError("Cognition requires path and memory_module_id, with optional learning settings")
        provider = config["memory_module_id"]
        if type(provider) is not str or not provider.strip() or provider != provider.strip():
            raise ValueError("memory_module_id must be nonempty trimmed text")
        if context.settings.max_frame_bytes < 65536:
            raise ValueError("Cognition requires max_frame_bytes >= 65536")
        self.context, self.provider = context, provider
        self.enable_revision = config.get("enable_revision", False)
        self.store = Store(config["path"], provider, self.enable_revision)
        self.japanese_store = None
        self.enable_japanese_review = config.get("enable_japanese_review", False)
        if self.enable_japanese_review and "japanese_path" not in config:
            raise ValueError("enable_japanese_review requires japanese_path")
        if "japanese_path" in config:
            store_class = ReviewStore if self.enable_japanese_review else JapaneseStore
            self.japanese_store = store_class(config["japanese_path"], provider)
            primary_files = _sqlite_paths(self.store.path)
            japanese_files = _sqlite_paths(self.japanese_store.path)
            if primary_files & japanese_files or any(
                left.samefile(right) for left in primary_files if left.exists()
                for right in japanese_files if right.exists()
            ):
                raise ValueError("Japanese annotations require a separate database and SQLite sidecar files")
        self.japanese_predicates = None
        if "japanese_predicates" in config:
            if self.japanese_store is None:
                raise ValueError("japanese_predicates requires japanese_path")
            self.japanese_predicates = predicate_index(config["japanese_predicates"])
        self.enable_observation_alignment = config.get("enable_observation_alignment", False)
        if self.enable_observation_alignment and self.japanese_predicates is None:
            raise ValueError("enable_observation_alignment requires japanese_predicates")
        self.dialogue = None
        self.pending_slot = None
        if config.get("enable_japanese_dialogue", False):
            if self.japanese_predicates is None:
                raise ValueError("enable_japanese_dialogue requires japanese_predicates")
            if not isinstance(getattr(context, "runtime_slots", None), RuntimeSlots):
                raise ValueError("enable_japanese_dialogue requires Runtime-wide admission")
            self.dialogue = Dialogue()
        self.pool = self.active = self.link = self.stop_task = None
        self.ready = self.closing = self.busy = self.bound = False
        context.provide(COGNITION_KEY, {"learn": self.learn, "inspect": self.inspect})
        if self.enable_revision:
            context.provide(COGNITION_REVISION_KEY, {"correct": self.correct, "get_revision": self.get_revision})
        if self.japanese_store is not None:
            context.provide(COGNITION_JAPANESE_KEY, {
                "teach": self.teach_japanese,
                "correct": self.correct_japanese,
                "get_annotation": self.get_japanese_annotation,
                "segment": self.segment_japanese,
                "inspect_form": self.inspect_japanese_form,
            })
        if self.japanese_predicates is not None:
            context.provide(COGNITION_STRUCTURE_KEY, {"interpret": self.interpret_japanese})
        if self.enable_observation_alignment:
            context.provide(COGNITION_OBSERVATION_ALIGNMENT_KEY, {"compare": self.compare_observation})
        if self.dialogue is not None:
            context.provide(COGNITION_DIALOGUE_KEY, {"submit_turn": self.submit_turn})
        if self.enable_japanese_review:
            context.provide(COGNITION_REVIEW_KEY, {
                "propose": self.propose_japanese_review,
                "get_candidate": self.get_japanese_review,
                "decide": self.decide_japanese_review,
            })

    async def _usage(self, active):
        usage = Usage(OperatingState.RUNNING, True, active, 1)
        contracts = {COGNITION_KEY: usage}
        if self.enable_revision:
            contracts[COGNITION_REVISION_KEY] = usage
        if self.japanese_store is not None:
            contracts[COGNITION_JAPANESE_KEY] = usage
        if self.japanese_predicates is not None:
            contracts[COGNITION_STRUCTURE_KEY] = usage
        if self.enable_observation_alignment:
            contracts[COGNITION_OBSERVATION_ALIGNMENT_KEY] = usage
        if self.dialogue is not None:
            contracts[COGNITION_DIALOGUE_KEY] = usage
        if self.enable_japanese_review:
            contracts[COGNITION_REVIEW_KEY] = usage
        await self.context.core.publish_usage(usage, contracts=contracts)

    async def _work(self, function, *args):
        return await _settled(asyncio.get_running_loop().run_in_executor(self.pool, function, *args))

    async def start(self):
        if self.pool is not None or self.closing:
            raise RuntimeError("Cognition cannot be started twice")
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ntk-cognition")
        try:
            await self._work(self._open_stores)
            self.ready = True
            await self._usage(0)
        except BaseException:
            await self.stop()
            raise

    def _open_stores(self):
        self.store.open()
        if self.japanese_store is not None:
            self.japanese_store.open()

    def _close_stores(self):
        try:
            if self.japanese_store is not None:
                self.japanese_store.close()
        finally:
            self.store.close()

    async def run(self):
        try:
            await asyncio.Event().wait()
        finally:
            self.ready = False
            self.closing = True

    async def learn(self, record_id, *, tokens, concepts):
        try:
            args = annotations(record_id, tokens, concepts)
        except (ValueError, TypeError) as error:
            return OperationFailure("cognition.invalid", str(error))
        return await self._submit("learn", *args)

    async def inspect(self, token, *, source_kind=None, after=0, limit=8):
        try:
            args = query(token, source_kind, after, limit)
        except (ValueError, TypeError) as error:
            return OperationFailure("cognition.invalid", str(error))
        return await self._submit("inspect", *args)

    async def get_revision(self, record_id):
        if not self.enable_revision:
            return OperationFailure("cognition.disabled", "Annotation revision is not enabled")
        try:
            identifier(record_id)
        except (ValueError, TypeError) as error:
            return OperationFailure("cognition.invalid", str(error))
        return await self._submit("get_revision", record_id)

    async def correct(self, record_id, *, command_id, expected_revision, tokens, concepts):
        if not self.enable_revision:
            return OperationFailure("cognition.disabled", "Annotation revision is not enabled")
        try:
            args = annotations(record_id, tokens, concepts)
            _validate_correction(command_id, expected_revision)
        except (ValueError, TypeError) as error:
            return OperationFailure("cognition.invalid", str(error))
        return await self._submit("correct", *args, command_id, expected_revision)

    async def teach_japanese(self, record_id, *, annotation):
        try:
            surfaces, base_forms = parse_annotation(annotation)
            args = annotations(record_id, surfaces, [])
        except (ValueError, TypeError) as error:
            return OperationFailure("cognition.invalid", str(error))
        return await self._submit("learn", *args, base_forms, store=self.japanese_store)

    async def correct_japanese(self, record_id, *, command_id, expected_revision, annotation):
        try:
            surfaces, base_forms = parse_annotation(annotation)
            args = annotations(record_id, surfaces, [])
            _validate_correction(command_id, expected_revision)
        except (ValueError, TypeError) as error:
            return OperationFailure("cognition.invalid", str(error))
        return await self._submit(
            "correct", *args, base_forms, command_id, expected_revision, store=self.japanese_store,
        )

    async def get_japanese_annotation(self, record_id):
        try:
            identifier(record_id)
        except (ValueError, TypeError) as error:
            return OperationFailure("cognition.invalid", str(error))
        return await self._submit("get_annotation", record_id, store=self.japanese_store)

    async def segment_japanese(self, text, *, limit=3):
        try:
            atom(text)
            if type(limit) is not int or not 1 <= limit <= 3:
                raise ValueError("limit requires an integer in 1..3")
        except (ValueError, TypeError) as error:
            return OperationFailure("cognition.invalid", str(error))
        return await self._submit("segment", text, limit, self.context.settings.max_frame_bytes,
                                  store=self.japanese_store)

    async def inspect_japanese_form(self, surface, base_form, *, after=0, limit=8):
        try:
            args = form_query(surface, base_form, after, limit)
        except (ValueError, TypeError) as error:
            return OperationFailure("cognition.invalid", str(error))
        return await self._submit("inspect_form", *args, store=self.japanese_store)

    async def interpret_japanese(self, text):
        try:
            atom(text)
        except (ValueError, TypeError) as error:
            return OperationFailure("cognition.invalid", str(error))
        return await self._submit("interpret", text, self.japanese_predicates,
                                  self.context.settings.max_frame_bytes, store=self.japanese_store)

    async def compare_observation(self, text, *, event):
        try:
            atom(text)
            event = event_values(event)
        except (ValueError, TypeError) as error:
            return OperationFailure("cognition.invalid", str(error))
        return await self._submit(
            "compare_observation", text, self.japanese_predicates, event,
            self.context.settings.max_frame_bytes, store=self.japanese_store,
        )

    async def submit_turn(self, conversation_id, *, turn, text):
        try:
            validate_turn(conversation_id, turn, text)
        except (ValueError, TypeError) as error:
            return OperationFailure("dialogue.invalid", str(error))
        return await self._submit("dialogue", conversation_id, turn, text)

    async def _resolve_slot(self):
        conversation_id, token = self.pending_slot
        while True:
            try:
                owned = await self.context.runtime_slots.owns(COGNITION_DIALOGUE_KEY, MAX_CONVERSATIONS, token)
                break
            except TimeoutError:
                # Only inspect the original token. Management request IDs are
                # private to the child channel; callers keep their own deadline.
                if self.closing:
                    raise asyncio.CancelledError
                await asyncio.sleep(.1)
        if not owned:
            await self._work(self.dialogue.discard_first, conversation_id)
        self.pending_slot = None
        return owned

    async def _admit_dialogue(self, conversation_id, turn, text):
        # The owned _execute task serializes this provider, even after the
        # caller leaves. Resolve a previous uncertain claim before exposing a
        # receipt or admitting another turn. An unavailable channel leaves the
        # provisional receipt intact for the next explicit call.
        if self.pending_slot is not None:
            await self._resolve_slot()
        if turn != 1 or conversation_id in self.dialogue.conversations:
            return await self._work(self._dialogue_turn, conversation_id, turn, text)
        slots = self.context.runtime_slots
        try:
            available = await slots.available(COGNITION_DIALOGUE_KEY, MAX_CONVERSATIONS)
        except TimeoutError:
            return TemporaryUnavailable("Could not check runtime capacity before admission")
        if not available:
            return OperationFailure("dialogue.capacity", "The runtime conversation capacity is full")
        receipt = await self._work(self._dialogue_turn, conversation_id, turn, text)
        if isinstance(receipt, OperationFailure):
            return receipt
        # Interpretation may fail, so claim only after the worker has prepared
        # the first receipt. No other handler can observe it until this task
        # settles. Core receives an opaque token, never the text or dialogue ID.
        token = uuid4().hex
        self.pending_slot = conversation_id, token
        try:
            acquired = await slots.claim(COGNITION_DIALOGUE_KEY, MAX_CONVERSATIONS, token)
        except TimeoutError:
            if await self._resolve_slot():
                return receipt
            return TemporaryUnavailable("The first turn was not admitted; its slot was not acquired")
        if not acquired:
            await self._work(self.dialogue.discard_first, conversation_id)
            receipt = OperationFailure("dialogue.capacity", "The runtime conversation capacity is full")
        self.pending_slot = None
        return receipt

    def _dialogue_turn(self, conversation_id, turn, text):
        def interpret(statement):
            # Use the same response budget as direct clause interpretation in both placements.
            return self.japanese_store.execute(
                "interpret", statement, self.japanese_predicates, self.context.settings.max_frame_bytes,
            )
        return self.dialogue.submit(conversation_id, turn, text, interpret)

    async def propose_japanese_review(self, candidate_id, record_id, *, reason, annotation, expected_revision):
        try:
            validate_proposal(candidate_id, reason, expected_revision)
            surfaces, base_forms = parse_annotation(annotation)
            args = annotations(record_id, surfaces, [])
        except (ValueError, TypeError) as error:
            return OperationFailure("review.invalid", str(error))
        return await self._submit(
            "propose", *args, base_forms, candidate_id, reason, expected_revision, store=self.japanese_store,
        )

    async def get_japanese_review(self, candidate_id):
        try:
            candidate_identifier(candidate_id)
        except ValueError as error:
            return OperationFailure("review.invalid", str(error))
        return await self._submit("get_candidate", candidate_id, store=self.japanese_store)

    async def decide_japanese_review(self, candidate_id, *, decision):
        try:
            candidate_identifier(candidate_id)
            if type(decision) is not str or decision not in ("approve", "reject"):
                raise ValueError("decision must be approve or reject")
        except ValueError as error:
            return OperationFailure("review.invalid", str(error))
        return await self._submit("decide", candidate_id, decision, store=self.japanese_store)

    async def _submit(self, operation, *args, store=None):
        if not self.ready or self.closing or self.busy:
            return TemporaryUnavailable("Cognition is stopped or processing another operation")
        self.busy = True
        target = self.store if store is None else store
        self.active = asyncio.create_task(self._execute(target, operation, *args))
        if operation == "dialogue":
            # Let the data caller's cancellation/timeout finish at its own
            # boundary. The provider keeps the turn, busy flag and cleanup task.
            return await wait_for_turn(self.active)
        return await _settled(self.active)

    async def _connect(self):
        core = self.context.core
        if not self.bound:
            candidates = await core.candidates(MEMORY_KEY, timeout=5)
            chosen = next((c for c in candidates if c.advertisement.module_id == self.provider), None)
            if chosen is None or MEMORY_CONTRACT not in chosen.advertisement.contracts:
                return TemporaryUnavailable("Selected Memory provider does not offer records/1")
            for usage in (chosen.module_usage, chosen.contract_usage):
                if usage.state != OperatingState.RUNNING or not usage.accepting or not usage.free:
                    return TemporaryUnavailable("Selected Memory provider has no available capacity")
            await core.bind(MEMORY_KEY, self.provider, timeout=5)
            self.bound = True
        if self.link is None:
            self.link = await core.prepare(MEMORY_KEY, timeout=5)
        return None

    async def _recover(self, interruption_id=None):
        if self.link is not None:
            link, self.link = self.link, None
            await link.close()
        if not self.closing:
            if interruption_id is not None:
                await self.context.core.acknowledge_interruption(interruption_id, timeout=5)
            await self.context.core.health_check(module_ids=(self.provider,), timeout=5)

    async def _execute(self, store, operation, *args):
        primary_error = None
        try:
            await self._usage(1)
            if operation == "dialogue":
                return await self._admit_dialogue(*args)
            if operation in ("inspect", "get_revision", "get_annotation", "segment",
                             "inspect_form", "interpret", "compare_observation", "get_candidate"):
                return await self._work(store.execute, operation, *args)
            record_id = args[0]
            if operation == "decide":
                # Only a new approval writes a lesson. Rejections and historical
                # receipts must remain available even after source retirement.
                if args[1] == "reject":
                    return await self._work(store.execute, operation, *args)
                candidate = await self._work(store.execute, "get_candidate", args[0])
                if isinstance(candidate, OperationFailure):
                    return candidate
                if candidate["status"] != "pending":
                    return await self._work(store.execute, operation, *args)
                record_id = candidate["record_id"]
            try:
                unavailable = await self._connect()
                if unavailable is not None:
                    return unavailable
                record = await self.link.acall("get", record_id, timeout=5)
                if isinstance(record, LinkFailure):
                    await self._recover(record.interruption_id)
                    return record
                if isinstance(record, (OperationFailure, TemporaryUnavailable)):
                    return record
                if operation == "decide":
                    if record_fingerprint(record, record_id) != candidate["fingerprint"]:
                        return OperationFailure("review.conflict", "The candidate source has changed")
                    # No SQLite write transaction spans the RPC. The store checks
                    # status and revision again inside the atomic decision.
                    return await self._work(store.execute, operation, *args)
                try:
                    sample = observation(record, *args[:3])
                except (ValueError, TypeError) as error:
                    return OperationFailure("cognition.invalid", str(error))
                remaining = args[3:]
                if store is self.japanese_store:
                    sample["base_forms"], *remaining = remaining
                if operation == "propose":
                    remaining.extend((record["source"], record["content"]))
                return await self._work(store.execute, operation, sample, *remaining)
            except (OutcomeUnknown, TimeoutError, ProtocolError, ConnectionNotReadyError) as original:
                try:
                    await self._recover()
                except Exception as recovery_error:
                    raise original from recovery_error
                raise
        except BaseException as error:
            primary_error = error
            raise
        finally:
            try:
                if not self.closing:
                    await self._usage(0)
            except Exception as reporting_error:
                if primary_error is not None:
                    raise primary_error from reporting_error
                raise
            finally:
                self.busy = False

    async def stop(self):
        self.ready = False
        self.closing = True
        if self.stop_task is None:
            self.stop_task = asyncio.create_task(self._close())
        await _settled(self.stop_task)

    async def _close(self):
        try:
            if self.active is not None:
                await asyncio.gather(self.active, return_exceptions=True)
        finally:
            try:
                if self.link is not None:
                    await self.link.close()
                    self.link = None
            finally:
                if self.pool is not None:
                    try:
                        await self._work(self._close_stores)
                    finally:
                        self.pool.shutdown(wait=True)
                        self.pool = None


def factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    """Register configured learning contracts and return the unstarted service.

    Supply Core's initialization context, an absolute path and a memory_module_id.
    enable_revision and a separate absolute japanese_path enable additional
    contracts. japanese_predicates enables short-clause interpretation with
    the Japanese store. enable_observation_alignment adds comparison when
    predicates are configured. With those predicates, enable_japanese_dialogue
    also provides turn-based responses. Conversation receipts live only in this
    Runtime. enable_japanese_review adds explicit proposals and decisions when
    japanese_path is configured. Invalid settings raise ValueError. Startup
    validates the stores on the worker and closes them if initialization fails.
    """
    return _Cognition(context, config)
