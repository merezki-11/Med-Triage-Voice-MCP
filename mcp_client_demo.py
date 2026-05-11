# -*- coding: utf-8 -*-
"""
Direct Python MCP Client Demo
===============================
Connects directly to the MCP server via stdio and calls tools
programmatically. No browser or Inspector UI needed.

Run:
    .\\venv\\Scripts\\python.exe mcp_client_demo.py
"""
import sys, os, json, asyncio
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Path to our venv python and the server module
PYTHON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "venv", "Scripts", "python.exe")
SERVER_ARGS = ["-m", "mcp_server.server"]
CWD = os.path.dirname(os.path.abspath(__file__))

# Test transcript — skip audio step for speed
TEST_TRANSCRIPT = (
    "Hello, my name is Maria Garcia. I had severe stomach cramps and nausea "
    "last night after dinner. I have vomited twice and cannot keep water down. "
    "The pain is sharp and mostly in my lower right side. I feel very dizzy "
    "and lightheaded when I try to stand up. I am not on any medication."
)

async def run():
    server_params = StdioServerParameters(
        command=PYTHON,
        args=SERVER_ARGS,
        cwd=CWD,
    )

    print("\n=== Connecting to Med-Triage Voice MCP Server ===")
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # --- List tools ---
            tools = await session.list_tools()
            print(f"[OK] Connected! Tools available: {[t.name for t in tools.tools]}\n")

            # --- Call extract_clinical_data ---
            print("=== Calling: extract_clinical_data ===")
            result1 = await session.call_tool(
                "extract_clinical_data",
                arguments={"transcript": TEST_TRANSCRIPT}
            )
            clinical_json = result1.content[0].text
            clinical = json.loads(clinical_json)
            print(f"  Patient:   {clinical.get('patient_name')}")
            print(f"  Severity:  {clinical.get('severity_level')}")
            print(f"  Duration:  {clinical.get('duration')}")
            print(f"  Symptoms:  {clinical.get('primary_symptoms')}")
            print(f"  Triage:    {clinical.get('recommended_triage')[:80]}...")

            # --- Call build_fhir_bundle ---
            print("\n=== Calling: build_fhir_bundle ===")
            result2 = await session.call_tool(
                "build_fhir_bundle",
                arguments={"clinical_data_json": clinical_json}
            )
            bundle = json.loads(result2.content[0].text)
            resources = [e["resource"]["resourceType"] for e in bundle.get("entry", [])]
            print(f"  Bundle ID:  {bundle.get('id')}")
            print(f"  Resources:  {resources}")
            print(f"  Timestamp:  {bundle.get('timestamp')}")

            print("\n=== [PASS] MCP Server tools called successfully via Python client! ===\n")

if __name__ == "__main__":
    asyncio.run(run())
