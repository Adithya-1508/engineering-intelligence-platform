# Extension point for future Model Context Protocol (MCP) tools and integrations.
# Tools like GitHub, Filesystem, Terminal, Docker, and Browser will plug in here.

def get_registered_tools():
    """
    Returns a list of future MCP tool definitions.
    """
    return [
        {
            "name": "filesystem_read",
            "description": "Reads contents of a file in the workspace",
            "parameters": {"path": "string"}
        },
        {
            "name": "github_pulls",
            "description": "Lists recent pull requests in the repository",
            "parameters": {"limit": "integer"}
        },
        {
            "name": "terminal_exec",
            "description": "Executes a command inside the container shell",
            "parameters": {"cmd": "string"}
        }
    ]
