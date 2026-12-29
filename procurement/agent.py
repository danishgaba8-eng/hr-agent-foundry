"""Lab 15: create procurement-desk, the agent the HR assistant calls over A2A.

    uv run python -m procurement.agent https://<container app host>/mcp

Needs the project connection "procurement-tools". Running it again makes a new version of the same agent.
"""
import os
import sys

from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import (
    A2AProtocolConfiguration, AgentCard, AgentCardSkill, AgentEndpointConfig, MCPTool, PromptAgentDefinition,
    ProtocolConfiguration, ResponsesProtocolConfiguration,
)
from azure.identity import AzureCliCredential

from hr.workflow.leave_flow import load_env

NAME = "procurement-desk"
CONNECTION = "procurement-tools"
INSTRUCTIONS = """You answer questions from other agents about Northgate's suppliers, spend and contracts.

1. Use your tools for every figure. Copy numbers exactly; never add up, round or estimate.
2. Contractors and consultants are bought under the category Professional Services. If you are asked about IT
   contractors, use that category and say that the data doesn't separate IT contractors from other consultants.
3. Say which 12 months the figures cover.
4. You have no HR, employee or budget data. If you are asked for it, say so.
5. You can't change anything. If you are asked to hold, approve or edit something, say it has to go to the
   procurement team.
6. Answer in this one reply. Never say you will come back later.
Keep it short: the answer first, then a list of names, IDs and figures."""


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].startswith("https://") or not sys.argv[1].endswith("/mcp"):
        sys.exit("Usage: uv run python -m procurement.agent https://<container app host>/mcp")
    load_env()
    with AIProjectClient(endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"], credential=AzureCliCredential()) as project:
        connection = project.connections.get(CONNECTION)
        version = project.agents.create_version(agent_name=NAME, definition=PromptAgentDefinition(
            model=os.environ.get("FOUNDRY_MODEL", "gpt-4.1-mini"), instructions=INSTRUCTIONS, temperature=0.1,
            tools=[MCPTool(server_label="procurement_tools", server_url=sys.argv[1], require_approval="never",
                           project_connection_id=connection.id)]))
        project.agents.update_details(
            agent_name=NAME,
            agent_endpoint=AgentEndpointConfig(protocol_configuration=ProtocolConfiguration(
                responses=ResponsesProtocolConfiguration(), a2a=A2AProtocolConfiguration())),
            agent_card=AgentCard(
                version="1.0",
                description="Read-only answers about suppliers, spend and contracts. No HR, employee or budget data.",
                skills=[AgentCardSkill(id="supplier-spend", name="Suppliers, spend and contracts",
                                       description="Rank suppliers by spend or performance, total the spend, "
                                                   "and look up contract terms.")]))
        print(f"Created {version.name} version {version.version}, A2A on")
        print("Identity:", project.agents.get(agent_name=NAME).instance_identity)


if __name__ == "__main__":
    main()
