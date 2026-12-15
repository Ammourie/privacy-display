"""Pure privacy state: protection is ON if any source asks for it, unless excluded."""
from dataclasses import dataclass, field


@dataclass
class PrivacyState:
    manual: bool = False
    sources: set = field(default_factory=set)   # e.g. {"camera", "app"}
    excluded: bool = False                       # focused app is on the exclude list
    panic: bool = False                          # emergency off: blocks auto sources until cleared

    @property
    def active(self) -> bool:
        if self.panic:
            return False
        if self.manual:
            return True
        return bool(self.sources) and not self.excluded

    @property
    def mode(self) -> str:
        if self.panic: return "panic-disabled"
        if self.manual: return "manual"
        if self.sources and not self.excluded: return "auto:" + ",".join(sorted(self.sources))
        return "off"

    def set_source(self, name: str, on: bool):
        (self.sources.add if on else self.sources.discard)(name)
