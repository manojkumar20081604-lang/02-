from coding.agent import CodingService
from security.untrusted import wrap_untrusted
from tools.registry import Permission, ResultStatus, Tool, ToolResult


def coding_tools(service: CodingService) -> list[Tool]:
    def inspect_repository(query: str, repository: str = ".") -> str:
        return wrap_untrusted(
            f"repository {repository}",
            service.inspect(repository=repository, query=query),
        )

    def coding_status(repository: str = ".") -> str:
        return service.status(repository)

    def propose_code_change(request: str, repository: str = ".") -> ToolResult:
        proposal = service.propose(request, repository)
        return ToolResult(
            ResultStatus.ASK,
            (
                f"Proposal {proposal.id} for {proposal.repository}\n"
                f"{proposal.summary}\n\n{proposal.diff}\n\n"
                f"Apply it with apply_code_change(proposal_id=\"{proposal.id}\")."
            ),
        )

    def apply_code_change(proposal_id: str) -> ToolResult:
        result = service.apply(proposal_id)
        message = (
            f"Coding proposal {result.proposal_id} {result.status}.\n"
            f"Checkpoint: {result.checkpoint['ref']} "
            f"({result.checkpoint['commit']})\n"
            f"Command: {result.test_command}\n\n{result.test_output}"
        )
        status = (
            ResultStatus.DONE
            if result.status == "passed"
            else ResultStatus.UNVERIFIED
        )
        return ToolResult(status, message)

    return [
        Tool(
            name="inspect_repository",
            description=(
                "Inspect a Git repository in the coding folder, including relevant "
                "Python files. Use before proposing a code change."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The bug, feature, or area to find.",
                    },
                    "repository": {
                        "type": "string",
                        "description": "Repository path relative to the coding folder.",
                    },
                },
                "required": ["query"],
            },
            permission=Permission.SAFE,
            func=inspect_repository,
            timeout=60.0,
        ),
        Tool(
            name="propose_code_change",
            description=(
                "Inspect a Python repository and return a unified diff proposal. "
                "This does not write files. Show the diff to the user before applying."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "request": {
                        "type": "string",
                        "description": "The code change or bug fix to make.",
                    },
                    "repository": {
                        "type": "string",
                        "description": "Repository path relative to the coding folder.",
                    },
                },
                "required": ["request"],
            },
            permission=Permission.SAFE,
            func=propose_code_change,
            timeout=180.0,
        ),
        Tool(
            name="apply_code_change",
            description=(
                "Apply a previously proposed coding diff after explicit approval, "
                "then run pytest in a restricted copy and report real output."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "proposal_id": {
                        "type": "string",
                        "description": "Proposal id from propose_code_change.",
                    }
                },
                "required": ["proposal_id"],
            },
            permission=Permission.CONFIRM,
            func=apply_code_change,
            timeout=300.0,
            confirmation=lambda arguments: service.confirmation_text(
                str(arguments.get("proposal_id", ""))
            ),
        ),
        Tool(
            name="coding_status",
            description="Show the coding repository, HEAD, status, and indexed file count.",
            parameters={
                "type": "object",
                "properties": {
                    "repository": {
                        "type": "string",
                        "description": "Repository path relative to the coding folder.",
                    }
                },
            },
            permission=Permission.SAFE,
            func=coding_status,
        ),
    ]
