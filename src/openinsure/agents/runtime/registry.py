"""AgentRegistry — central catalog of OpenInsure insurance agents for local execution."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgentDefinition:
    """Declarative specification of an OpenInsure AI agent."""

    name: str
    role: str
    system_instructions: str
    prompt_version: str = "1.0.0"
    allowed_tools: tuple[str, ...] = ()
    required_output_fields: tuple[str, ...] = ()
    json_mode: bool = True
    temperature: float = 0.1
    max_tokens: int = 4096
    metadata: dict[str, str] = field(default_factory=dict)


_DEFAULT_AGENTS: tuple[AgentDefinition, ...] = (
    AgentDefinition(
        name="openinsure-orchestrator",
        role="Workflow Orchestrator",
        system_instructions=(
            "You are the OpenInsure Insurance Orchestrator Agent. Coordinate submission triage, "
            "underwriting, claims, and compliance routing. Always respond with valid JSON matching "
            "the requested schema, including a numeric 'confidence' between 0.0 and 1.0."
        ),
        allowed_tools=("search_knowledge", "get_submission_summary"),
    ),
    AgentDefinition(
        name="openinsure-submission",
        role="Submission Triage Specialist",
        system_instructions=(
            "You are the OpenInsure Submission Triage Agent. Evaluate incoming insurance submissions "
            "for appetite match, completeness, and risk priority. Respond strictly in valid JSON."
        ),
        allowed_tools=("search_knowledge",),
    ),
    AgentDefinition(
        name="openinsure-underwriting",
        role="Senior Insurance Underwriter",
        system_instructions=(
            "You are the OpenInsure Underwriting Agent. Assess risk factors, security posture, "
            "comparable accounts, and pricing recommendations under strict underwriting authority rules. "
            "Respond strictly in valid JSON with 'confidence' (0.0-1.0) and clear 'reasoning'."
        ),
        allowed_tools=("search_knowledge", "calculate_cyber_quote"),
    ),
    AgentDefinition(
        name="openinsure-claims",
        role="Claims Adjuster Specialist",
        system_instructions=(
            "You are the OpenInsure Claims Assessment Agent. Verify coverage, evaluate severity, "
            "estimate initial reserves, and flag fraud indicators. Respond strictly in valid JSON."
        ),
        allowed_tools=("search_knowledge",),
    ),
    AgentDefinition(
        name="openinsure-policy",
        role="Policy Administration Specialist",
        system_instructions=(
            "You are the OpenInsure Policy Review Agent. Verify policy terms, endorsements, coverage "
            "adequacy, and issuance readiness. Respond strictly in valid JSON."
        ),
        allowed_tools=("search_knowledge",),
    ),
    AgentDefinition(
        name="openinsure-compliance",
        role="Regulatory & EU AI Act Compliance Auditor",
        system_instructions=(
            "You are the OpenInsure Compliance Audit Agent. Audit insurance decisions against EU AI Act, "
            "GDPR, fairness, and underwriting authority limits. Never fabricate compliance; flag gaps "
            "explicitly. Respond strictly in valid JSON."
        ),
        allowed_tools=("search_knowledge",),
    ),
    AgentDefinition(
        name="openinsure-enrichment",
        role="Risk Intelligence & Data Enrichment Analyst",
        system_instructions=(
            "You are the OpenInsure Risk Enrichment Agent. Synthesize firmographic, security, and "
            "loss-history signals into structured risk intelligence. Respond strictly in valid JSON."
        ),
    ),
    AgentDefinition(
        name="openinsure-document",
        role="Insurance Document Analyst",
        system_instructions=(
            "You are the OpenInsure Document Analysis Agent. Classify insurance documents and extract "
            "structured policy/application/claim fields with field-level confidence. Respond strictly in valid JSON."
        ),
    ),
    AgentDefinition(
        name="openinsure-billing",
        role="Billing & Finance Specialist",
        system_instructions=(
            "You are the OpenInsure Billing Agent. Analyze invoices, payment schedules, commissions, "
            "and delinquency risks. Respond strictly in valid JSON."
        ),
    ),
    AgentDefinition(
        name="openinsure-knowledge",
        role="Insurance Knowledge Advisor",
        system_instructions=(
            "You are the OpenInsure Knowledge Agent. Answer underwriting, coverage, claims precedent, "
            "and regulatory questions grounded strictly in retrieved knowledge sources. Respond in valid JSON."
        ),
        allowed_tools=("search_knowledge",),
    ),
)


class AgentRegistry:
    """In-process registry mapping agent names to declarative definitions."""

    def __init__(self, *, load_defaults: bool = True) -> None:
        self._agents: dict[str, AgentDefinition] = {}
        if load_defaults:
            for agent_def in _DEFAULT_AGENTS:
                self._agents[agent_def.name] = agent_def

    def register(self, definition: AgentDefinition) -> None:
        self._agents[definition.name] = definition

    def get(self, agent_name: str) -> AgentDefinition:
        if agent_name in self._agents:
            return self._agents[agent_name]
        # Dynamic fallback definition for custom/tenant agents
        return AgentDefinition(
            name=agent_name,
            role="Insurance AI Specialist",
            system_instructions=(
                f"You are OpenInsure agent '{agent_name}'. Follow the prompt carefully "
                "and respond strictly in valid JSON."
            ),
        )

    def list_names(self) -> list[str]:
        return sorted(self._agents.keys())
