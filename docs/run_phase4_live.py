import argparse
import asyncio
import base64
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cached-graph", type=Path)
    args = parser.parse_args()
    load_dotenv()
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "sketchscaffold.server"],
        env=dict(os.environ),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as client:
            await client.initialize()
            names = [t.name for t in (await client.list_tools()).tools]
            print("MCP tools:", names, flush=True)
            image = base64.b64encode(
                Path("eval/generated/images/generated_01.png").read_bytes()
            ).decode()
            if args.cached_graph:
                graph = json.loads(args.cached_graph.read_text())
                print("Known-graph wiring check; live parsing skipped", flush=True)
            else:
                result = await client.call_tool("parse_sketch", {"image_base64": image})
                if result.isError:
                    print("Parse failed:", result.content, flush=True)
                    return 1
                graph = result.structuredContent
            print("Parsed graph:", json.dumps(graph), flush=True)
            if not args.cached_graph:
                Path("docs/phase4-parsed.json").write_text(json.dumps(graph, indent=2))
            compose = await client.call_tool("generate_compose", {"graph": graph})
            print("Compose generated:", not compose.isError, flush=True)
            if compose.isError:
                return 1
            wiring = await client.call_tool("run_wiring_checks", {"graph": graph})
            prefix = "phase4-known-graph" if args.cached_graph else "phase4-live"
            Path(f"docs/{prefix}-wiring.json").write_text(wiring.model_dump_json(indent=2))
            print("Wiring:", wiring.structuredContent, flush=True)
            if (
                wiring.isError
                or wiring.structuredContent.get("status") != "Compose wiring validated"
            ):
                return 1
            return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
