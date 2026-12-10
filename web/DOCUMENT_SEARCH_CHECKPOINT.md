# Document search MCP checkpoint

Scope: Read-only stdio MCP search over text and PDF files in Gemma Files. SQLite FTS5 stores short passages, tracks file changes, and records PDF pages or text line groups. The Find chat button and `/find` route retrieve passages, stream a grounded Gemma answer, and show local source links. Indexing and links stay on this Mac.

Edited: `web/document_search.py`, `web/document_search_mcp_server.py`, `web/document_search_mcp_client.py`, `web/chat.py`, `web/routes_files.py`, `web/static/index.html`, `web/static/app.js`, `README.md`, `test_document_search_mcp.py`.

Checks: 46 files and 3,545 passages indexed into a 9 MB local database; MCP client returned document passages and page links; full chat answered the DAMA interoperability question from page 261; web API emitted source, token, and done events; cited PDF route returned HTTP 200; 21 focused tests passed; JavaScript syntax parsed successfully. Server restarted after edits.

Limits: Search is lexical full-text search. Scanned PDFs need OCR. Source links are displayed in text and excluded from speech.
