\# SpaceHunter Mini - Smart Storage Detective



SpaceHunter is a \*\*read-only\*\* MCP (Model Context Protocol) server for Windows that helps Claude

Desktop understand what is using disk space. It never deletes, moves, renames or modifies anything.



Built with Python and FastMCP (stdio transport, started with `mcp.run()`).

## Demo Video

[Watch SpaceHunter Demo](https://raw.githubusercontent.com/sari34314/spacehunter-mcp/main/Spacehunter-Demo.mp4)

\## Tools



| Tool | What it does |

|---|---|

| `scan\_large\_files` | Finds the largest files in a folder (name, path, size in MB, last modified date). |

| `find\_duplicate\_files` | Finds files with identical content (grouped by size first, then SHA-256 computed in chunks). Reports copies and estimated savings. |

| `analyze\_folders` | Finds large folders (size, file count, subfolder count). Shows the deepest folder when one subfolder holds about 90% or more of its parent. |

| `generate\_cleanup\_report` | Broad report for one folder: findings, estimates, suggestions, warnings and a disclaimer, kept strictly separate. |



Every tool has a detailed description (what it does, when to use it and when not to, parameters and

return values), type hints and Pydantic validation.



\## Requirements



\- Windows

\- Python 3.12

\- Claude Desktop (to use the server) and Node.js (only for MCP Inspector)



\## Installation



```powershell

python -m venv .venv

.\\.venv\\Scripts\\Activate.ps1

pip install -r requirements.txt

```



`requirements.txt` pins `mcp\[cli]<2` because MCP 2.x renamed `FastMCP`.



\## Run the tests



```powershell

python -m pytest -v

```



The tests only use temporary folders, never personal files. One test is skipped if Windows does not

allow creating symbolic links for your user.



\## Test with MCP Inspector



```powershell

npx @modelcontextprotocol/inspector python server.py

```



Open the printed address, click \*\*Connect\*\*, open the \*\*Tools\*\* tab and run any of the four tools.



\## Connect to Claude Desktop



Open Claude Desktop's MCP configuration file (`claude\_desktop\_config.json`) and add the server

under `mcpServers`. Use the Python of the project's virtual environment and the full path of

`server.py` (double backslashes are required in JSON):



```json

{

&#x20; "mcpServers": {

&#x20;   "spacehunter": {

&#x20;     "command": "C:\\\\path\\\\to\\\\SpaceHunter\\\\.venv\\\\Scripts\\\\python.exe",

&#x20;     "args": \[

&#x20;       "C:\\\\path\\\\to\\\\SpaceHunter\\\\server.py"

&#x20;     ]

&#x20;   }

&#x20; }

}

```



Restart Claude Desktop, then ask, for example:



\- "Show me the 3 largest files in C:\\Users\\<name>\\Downloads"

\- "Do I have duplicate files in C:\\Users\\<name>\\Downloads?"

\- "Which folders are large in C:\\Users\\<name>\\Downloads?"

\- "My Downloads folder is full, what should I delete?" (uses `generate\_cleanup\_report`)



\## How questions map to tools



Claude chooses the tool by the question, and each tool returns only its own type of data:



\- "give me the biggest file" -> `scan\_large\_files` with `limit=1`

\- "files above 30 MB" / "folders above 5000 MB" -> the matching `min\_size\_mb`

\- "the 8 largest folders" -> `analyze\_folders` with `limit=8` and `min\_size\_mb=0`

\- a broad question about a full folder -> `generate\_cleanup\_report` on that folder only



The server never scans the whole computer. For "the biggest file on my computer", Claude calls the

tool once per allowed folder and combines the answers.



\## Paging and limits



\- Lists are sorted by size (largest first) \*\*before\*\* they are cut.

\- At most 50 results per call. Each response includes `total\_found` and `has\_more`.

\- Use `offset` to get the next page. If the user asks for "all" results, Claude first warns about the

&#x20; number of items and calls needed, and continues only after the user confirms.

\- Every call scans the folder again, so results may differ slightly between calls if files change.

\- A scan stops at 200,000 files or 60 seconds and returns partial results (`partial: true` with a note).

\- Sizes use 1 MB = 1024 x 1024 bytes.



\## Response format



Success:



```json

{"ok": true, "data": {"summary": {}, "files": \[]}, "error": null}

```



Failure:



```json

{"ok": false, "data": null, "error": {"code": "PATH\_NOT\_ALLOWED", "message": "...", "hint": "..."}}

```



List tools return `data.summary` with `total\_found`, `returned`, `offset`, `has\_more`, `partial`,

`skipped` and an optional `note` (plus `total\_savings\_mb` for duplicates and `fallback\_used` for

folders).



Error codes: `INVALID\_PATH`, `PATH\_NOT\_ALLOWED`, `PERMISSION\_DENIED`, `INVALID\_PARAMETER`,

`SCAN\_INTERRUPTED`. Stack traces are never exposed; details go to stderr only.



\## Security



\- Only folders inside the allowed list in `config.py` can be scanned (default: Downloads, Desktop,

&#x20; Videos, Pictures, Music and a demo folder; Documents is disabled by default).

\- Always blocked, even inside an allowed folder: `C:\\Windows`, `Program Files`,

&#x20; `Program Files (x86)`, `ProgramData`, `$Recycle.Bin`, `System Volume Information`, `AppData`,

&#x20; `.ssh`, and any drive root as a starting point.

\- Paths are validated on the server (absolute paths only, no `..`).

\- Symbolic links and Windows junctions are not followed. They are skipped and counted in `skipped`.

\- Permission errors, missing files and files that change during a scan do not crash the server.

\- No shell commands, no file contents are exposed, and nothing is printed to stdout (logging goes to stderr).



To allow another folder, add it to `ALLOWED\_FOLDERS` in `config.py` and restart Claude Desktop.



\## Project structure



```text

SpaceHunter/

&#x20;   server.py                    registers the tools and calls the services

&#x20;   config.py                    allowed/blocked folders, limits, defaults

&#x20;   models/

&#x20;       schemas.py               response models, error codes, validation

&#x20;   services/

&#x20;       common/                  path validation, safe folder walking, scan limits

&#x20;       file\_scanner/            scan\_large\_files

&#x20;       folder\_analyzer/         analyze\_folders

&#x20;       duplicate\_finder/        find\_duplicate\_files

&#x20;       report\_generator/        generate\_cleanup\_report

&#x20;   tests/                       pytest tests with temporary folders

&#x20;   README.md

&#x20;   requirements.txt

```



The services know nothing about MCP and can be tested on their own.



\## Future expansion (not implemented)



Cleanup plans, cleanup simulation, user approval through a reliable host mechanism (MCP Elicitation),

safe cleanup that moves approved files to the Recycle Bin only, and a before/after report. Cleanup stays

disabled if the host cannot provide reliable approval.

