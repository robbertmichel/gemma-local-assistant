"""Connect Gemma's Excel requests to the local stdio MCP server."""

import asyncio
import json
from pathlib import Path
import re
import sys

import local_gemma as ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from assistant import MODEL_NAME, PERSONA_PROMPT
from web.bookkeeping_skill import review_instructions
from web.context_filter import relevant_history
from web.tool_checks import validate_call
from web.excel_receipts import WRITE_TOOLS, WriteLedger, result_payload
from web.generated_reply import checked_reply


ROOT = Path(__file__).resolve().parents[1]
EXCEL_INTENT = re.compile(r"\bexcel\b|\bspreadsheet\b|\bworkbook\b|\.xlsx\b|^/excel\b", re.I)
WRITE_INTENT = re.compile(r"\b(?:create|build|edit|change|update|write|fill|add|correct|fix)\b", re.I)
READ_ONLY = re.compile(r"\b(?:do not|don['’]t|never)\s+(?:alter|create|build|edit|change|update|modify|write|fill|add|correct|fix|save|delete|remove)\b|\bread[ -]?only\b|\bjust report\b", re.I)
AUDIT_INTENT = re.compile(r"\b(?:audit|discrepanc(?:y|ies)|mistakes?|errors?|reconcil(?:e|iation)|check (?:this|the) (?:file|workbook|spreadsheet))\b", re.I)


def wants_excel(prompt: str, path: str | None = None) -> bool:
    return bool(EXCEL_INTENT.search(prompt) or (path and Path(path).suffix.lower() == ".xlsx"))


def allowed_tools(prompt: str, offered) -> list:
    may_write = bool(WRITE_INTENT.search(prompt)) and not READ_ONLY.search(prompt) and not review_instructions(prompt)
    return [tool for tool in offered if may_write or tool.name not in {"preview_write_cells", "write_cells", "create_workbook"}]


def _limit_answer(messages: list[dict], emit, ledger=None) -> str:
    if ledger is not None:
        ledger.failed = True
        answer = ledger.answer()
        emit({"type": "token", "text": answer})
        return answer
    messages.append({"role": "system", "content": (
        "The Excel tool-call limit has been reached. Answer from the tool results already present. "
        "State clearly which parts of the request remain unverified or unfinished. "
        "Do not imply that another workbook check was run."
    )})
    from web.execution_scope import current_execution
    execution = current_execution()
    execution.check_cancelled()
    response = ollama.chat(model=MODEL_NAME, messages=messages, tools=[],
                           think=False, options={"num_ctx": 8192, "num_predict": 600},
                           cancelled=execution.cancelled)
    execution.check_cancelled()
    answer = checked_reply((response.message.content or "").strip())
    if not answer:
        answer = "I reached the Excel check limit before finishing. Please ask about a smaller part of the workbook."
    emit({"type": "token", "text": answer})
    return answer


async def _run(prompt: str, history: list[dict], emit, path: str | None = None) -> str:
    from web.execution_scope import current_execution
    execution = current_execution()
    execution.check_cancelled()
    params = StdioServerParameters(command=sys.executable, args=["-m", "web.excel_mcp_server"], cwd=str(ROOT))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            offered = allowed_tools(prompt, (await session.list_tools()).tools)
            names = {tool.name for tool in offered}
            ledger = WriteLedger() if names & WRITE_TOOLS else None
            schemas = {tool.name: tool.inputSchema for tool in offered}
            tools = [{"type": "function", "function": {"name": tool.name,
                      "description": tool.description or "", "parameters": tool.inputSchema}}
                     for tool in offered]
            messages = [{"role": "system", "content": (
                PERSONA_PROMPT + " You have local Excel MCP tools. Work only with .xlsx files in "
                "Gemma Files. List workbooks when the name is unclear. Read sheet names before "
                "reading ranges. Use exact values from tools; never invent spreadsheet contents. "
                "For questions that filter table rows, use filter_table with an exact sheet and column header. "
                "Report the matching count, note when rows are limited, and cite the returned sheet and cell addresses. "
                "Filtered formula cells use saved cached results and are not recalculated. "
                "For a questioned formula or total, use inspect_cell to report its formula, cached result, "
                "and targeted arithmetic_check. A match for a simple SUM checks cached operands only; "
                "unsupported or unverifiable formulas must not be called correct. "
                "Create or edit a workbook only when the user asks. Before write_cells, call preview_write_cells "
                "with the exact intended cells, inspect current and proposed values, then pass its preview_token "
                "to write_cells. If the preview reveals an unclear or unintended overwrite, ask the user first. "
                "Edits save a new copy. Report whether the saved values were verified. "
                "Mention the saved filename. Formulas are stored but not recalculated here. "
                "For discrepancy or audit requests, use audit_workbook and ground every finding in its sheet and cell. "
                "Distinguish confirmed arithmetic mismatches from formula errors needing review. "
                "An unfinished year does not imply missing future entries. State audit limits clearly. "
                "If the user names a cell, inspect that exact cell on the specified sheet. If the sheet is unclear, "
                "identify the possible sheets or ask which sheet; never infer a cell value from the absence of formula errors. "
                "A cached result is not proof that a formula is correct. Never say a financial calculation works "
                "unless an arithmetic check actually verified it."
            )}]
            skill = review_instructions(prompt)
            if skill:
                messages.append({"role": "system", "content": skill})
            for item in relevant_history(prompt, history, path)[-6:]:
                if isinstance(item, dict) and item.get("role") in {"user", "assistant"} and isinstance(item.get("content"), str):
                    messages.append({"role": item["role"], "content": item["content"][:1500]})
            if path and Path(path).suffix.lower() == ".xlsx":
                attached = Path(path)
                if attached.parent.parent.name == "uploads":
                    token = "@upload/" + attached.parent.name
                else:
                    token = attached.relative_to(ROOT / "Gemma Files").as_posix()
                prompt = f"{prompt or 'Inspect this workbook.'}\n\nAttached workbook name for Excel tools: {token}"
            messages.append({"role": "user", "content": prompt[:4000]})
            if path and Path(path).suffix.lower() == ".xlsx" and AUDIT_INTENT.search(prompt) and "audit_workbook" in names:
                emit({"type": "status", "text": "Excel: auditing workbook"})
                try:
                    result = await session.call_tool("audit_workbook", arguments={"name": token})
                    result_text = json.dumps(result.structuredContent, default=str) if result.structuredContent else "\n".join(
                        block.text for block in result.content if block.type == "text")
                    if result.isError:
                        result_text = "Tool error: " + result_text
                except Exception as exc:
                    result_text = "Tool error: " + str(exc)
                messages.append({"role": "system", "content": "Read-only full-workbook audit result follows. Report its findings and limits accurately: " + result_text[:24000]})
            invalid_calls = 0
            for _ in range(10):
                try:
                    response = ollama.chat(model=MODEL_NAME, messages=messages, tools=tools,
                                           think=False, options={"num_ctx": 8192, "num_predict": 600},
                                           cancelled=execution.cancelled)
                    execution.check_cancelled()
                except InterruptedError:
                    raise
                except Exception:
                    if ledger is None:
                        raise
                    ledger.failed = True
                    answer = ledger.answer()
                    emit({"type": "token", "text": answer})
                    return answer
                message = response.message
                if not message.tool_calls:
                    answer = ledger.answer() if ledger is not None else checked_reply((message.content or "").strip())
                    emit({"type": "token", "text": answer})
                    return answer
                messages.append(message.model_dump(exclude_none=True))
                for index, call in enumerate(message.tool_calls):
                    name = call.function.name
                    arguments, error = validate_call(name, call.function.arguments, schemas)
                    invalid_calls += bool(error or index >= 4)
                    writing = name in WRITE_TOOLS
                    if writing and ledger is not None and (index >= 4 or error):
                        ledger.failed = True
                    if index >= 4:
                        result_text = "Tool call skipped: at most four tools may run in one response."
                    elif error:
                        result_text = "Tool argument error: " + error
                    else:
                        execution.check_cancelled()
                        emit({"type": "status", "text": f"Excel: {name.replace('_', ' ')}"})
                        try:
                            request = ledger.prepare(name, arguments) if writing and ledger is not None else None
                            if ledger is not None:
                                ledger.execution.check_cancelled()
                            result = await session.call_tool(name, arguments=arguments)
                            result_text = json.dumps(result.structuredContent, default=str) if result.structuredContent else "\n".join(
                                block.text for block in result.content if block.type == "text")
                            if result.isError:
                                if request is not None:
                                    ledger.failed = True
                                result_text = "Tool error: " + result_text
                            elif request is not None:
                                ledger.accept(request, result_payload(result))
                        except InterruptedError:
                            raise
                        except Exception as exc:
                            if writing and ledger is not None:
                                ledger.failed = True
                            result_text = "Tool error: " + str(exc)
                    messages.append({"role": "tool", "tool_name": name, "content": result_text[:16000]})
                    if invalid_calls >= 3:
                        if ledger is not None:
                            return _limit_answer(messages, emit, ledger)
                        from web.execution_scope import current_execution
                        current_execution().status = 'unverified'
                        answer = 'I stopped after three invalid tool calls. The requested checks remain unverified; no further tool ran.'
                        emit({"type": "token", "text": answer})
                        return answer
            return _limit_answer(messages, emit, ledger)


def run_excel(prompt: str, history: list[dict], emit, path: str | None = None) -> str:
    return asyncio.run(_run(prompt, history, emit, path))
