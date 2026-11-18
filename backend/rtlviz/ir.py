"""Phase 2 inventory schema; independent of tools and presentation."""

from dataclasses import asdict, dataclass, field


@dataclass
class Source:
    file: str
    line: int
    col: int | None = None


@dataclass
class Port:
    name: str
    direction: str
    width: int
    signed: bool | None
    src: Source | None
    bits: list
    left: int
    right: int
    signed_source: str | None = None


@dataclass
class Register:
    id: str
    q: str
    width: int
    clock: str | None
    edge: str | None
    reset_kind: str
    reset_net: str | None
    reset_value: str | None
    reset_active: int | None
    enable: str | None
    enable_active: int | None
    src: Source | None
    q_bits: list
    enabled: bool | None = None


@dataclass
class Instance:
    name: str
    module: str
    parameters: dict
    connections: dict
    src: Source | None
    blackbox: bool
    reason: str | None


@dataclass
class Module:
    name: str
    base_name: str
    ports: list = field(default_factory=list)
    parameters: dict = field(default_factory=dict)
    parameter_source: str = 'elaborated'
    registers: list = field(default_factory=list)
    instances: list = field(default_factory=list)
    src: Source | None = None
    blackbox: bool = False
    warnings: list = field(default_factory=list)
    frontend: str | None = None
    requested_frontend: str | None = None
    parent_type: str | None = None
    status: str = 'fresh'
    based_on_revision: str | None = None
    current_revision: str | None = None
    changed_files: list = field(default_factory=list)
    elaboration_inputs: list = field(default_factory=list)
    error: str | None = None
    reachable: bool = False
    # Additive P5a facts. Analysis consumes these normalized IR records only.
    cells: dict = field(default_factory=dict)
    nets: dict = field(default_factory=dict)
    memories: list = field(default_factory=list)
    connectivity_available: bool = False


@dataclass
class Design:
    top: str
    modules: dict
    based_on_revision: str | None
    current_revision: str
    frontend: str
    requested_frontend: str
    warnings: list = field(default_factory=list)
    scope: str = 'full'
    status: str = 'fresh'
    changed_files: list = field(default_factory=list)
    split_results: list = field(default_factory=list)
    fallback_reason: str | None = None

    def to_dict(self):
        return asdict(self)


def reachable_module_keys(design: dict) -> set[str]:
    """Walk exact instance targets; split children are independent roots."""
    modules = design['modules']
    pending = [design['top']] + [r['child_key'] for r in design.get('split_results', [])]
    reached = set()
    while pending:
        key = pending.pop()
        if key in reached or key not in modules:
            continue
        reached.add(key)
        pending.extend(instance['module'] for instance in modules[key].get('instances', []))
    return reached
