"""Exercise the installed BSA tool over stdio against a project-selected Revit process."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def read(args):
    params = StdioServerParameters(command=str(args.python.resolve()), args=["-m","bsa.mcp_server"],
                                  env=dict(os.environ,BSA_PROJECT_ROOT=str(args.project.resolve())))
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        result = await session.call_tool("bsa_read_revit_storey",dict(model=args.model,pid=args.pid,
            level=args.level,out=args.out,architecture=args.architecture))
        if result.isError:
            raise ValueError(result.content[0].text)
        return json.loads(result.content[0].text)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python",type=Path,default=Path(sys.executable))
    parser.add_argument("--project",type=Path,required=True)
    parser.add_argument("--model",required=True)
    parser.add_argument("--pid",type=int,required=True)
    parser.add_argument("--level",required=True)
    parser.add_argument("--out",required=True)
    parser.add_argument("--architecture")
    print(json.dumps(asyncio.run(read(parser.parse_args())),indent=2))
