"""Archived V60 SDK adapter, bound only to the original V52 page views."""

from dataclasses import dataclass

from jev_compactor import Block, EvidenceError, JevSession, Selection
from jev_compactor.protocol import DEFAULT_INSTRUCTIONS, dumps, exchanges
from research.legacy import compact


def item(block: Block) -> dict[str, str]:
    """Encode only the explicit client-owned subset. No trust bits on the wire."""
    if block.role == "call":
        if block.name is None:
            raise ValueError("missing tool name")
        return dict(type="function_call", name=block.name, call_id=block.id, arguments=block.text)
    if block.role == "result":
        if block.call_id is None:
            raise ValueError("missing call id")
        return dict(type="function_call_output", call_id=block.call_id, output=block.text)
    return dict(role=block.role, content=block.text)


@dataclass(frozen=True, slots=True)
class Window:
    """One frozen host snapshot and objective. Discard on any source or permission change."""

    history: tuple[Block, ...]
    task: str
    budget: int
    instructions: str = DEFAULT_INSTRUCTIONS
    required: tuple[tuple[str, int, int], ...] = ()

    def __post_init__(self) -> None:
        if (
            type(self.history) is not tuple
            or type(self.required) is not tuple
            or any(type(span) is not tuple or len(span) != 3 for span in self.required)
        ):
            raise ValueError("freeze history and obligations first")
        tuple(exchanges(self.history))

    def items(self) -> list[dict[str, str]]:
        return [*(item(b) for b in self.history), dict(role="user", content=self.task)]

    def project(self, selection: Selection) -> list[dict[str, str]]:
        """Use exact original objects only. Never turn a partial observation into a full one."""
        selection.verify(
            self.history, self.task, instructions=self.instructions, required_ranges=self.required
        )
        if selection.budget != self.budget or any(d.retained and d.gaps for d in selection.audit):
            raise EvidenceError("changed budget or excerpt cannot be exported as a complete item")
        kept = set(selection.ids)
        chosen = tuple(b for b in self.history if b.id in kept)
        tuple(exchanges(chosen))
        return [*(item(b) for b in chosen), dict(role="user", content=self.task)]

    async def select(
        self,
        inputs: list[dict[str, str]],
        instructions: str,
        session: JevSession | None,
        *,
        deadline: float | None = None,
    ) -> tuple[list[dict[str, str]], Selection]:
        expected = self.items()
        if inputs != expected or instructions != self.instructions:
            raise EvidenceError("unexpected hidden, edited or unbound input")
        # Equality alone cannot detect nested mutations while the caller awaits.
        frozen = dumps(inputs)
        out = await compact(
            self.history,
            self.task,
            self.budget,
            jev=session,
            deadline=deadline,
            required_ranges=self.required,
            instructions=self.instructions,
        )
        if dumps(inputs) != frozen:
            raise EvidenceError("input changed while awaiting relevance")
        projected = self.project(out)
        if deadline is not None:
            import asyncio

            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError("expired before delivery")
        return projected, out
