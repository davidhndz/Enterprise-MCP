import asyncio

from mcp import Client

MCP_URL = "http://127.0.0.1:8000/mcp"

async def main() -> None:
    print("Connecting to MCP server...")
    async with Client(MCP_URL) as client:
        print("Connected to MCP server.")
        result = await client.list_tools()

        print(f"Tools discovered: {len(result.tools)}")

        for tool in result.tools:
            print(f"Tool: {tool.name}")

if __name__ == "__main__":
    asyncio.run(main())