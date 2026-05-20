# skills-search-mcp

MCP Server for Skills Search with Vector + BM25 Retrieval

## Features

- **Hybrid Search**: Combines BM25 keyword search and vector similarity search
- **Multiple Data Sources**: CC-Switch, skills.sh, GitHub
- **Lightweight**: Uses SQLite with FTS5 and sqlite-vss
- **Independent**: Runs without CC-Switch dependency

## Installation

```bash
pip install skills-search-mcp
```

Or from source:

```bash
cd skills-search-mcp
pip install -e .
```

## Usage

```bash
skills-search-mcp
```

## Configuration

Set environment variables:

```bash
export OPENAI_API_KEY=sk-...
export SKILLS_SEARCH_PORT=9876
```

## API Endpoints

- `GET /health` - Health check
- `GET /mcp` - MCP SSE endpoint
- `POST /api/search` - Search skills
- `GET /api/skills` - List all skills
- `GET /api/status` - Get index status

## Claude Code Integration

Add to `~/.claude.json`:

```json
{
  "mcpServers": {
    "skills-search": {
      "type": "sse",
      "url": "http://127.0.0.1:9876/mcp"
    }
  }
}
```

## License

MIT