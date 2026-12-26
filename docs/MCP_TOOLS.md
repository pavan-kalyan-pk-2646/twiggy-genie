# MCP server

Streamable HTTP at `/mcp`, built on the official Python SDK 2.x (`mcp.server.mcpserver.MCPServer`). Every request needs `Authorization: Bearer <token>`.

## Get a token

```bash
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Hyderabad","budget":500}'
```

PowerShell:

```powershell
Invoke-RestMethod -Method Post http://localhost:8000/api/eval/token -ContentType application/json `
  -Body '{"diet":"veg","allergens":["peanuts"],"city":"Hyderabad","budget":500}'
```

Each call creates a new user. Tokens last 24 hours. A signed-in customer can create a 7-day token on the Profile page.

## Connect a client

**MCP Inspector** (tested):

```bash
npx @modelcontextprotocol/inspector --cli http://localhost:8000/mcp --transport http \
  --header "Authorization: Bearer YOUR_TOKEN" --method tools/list
```

For the visual version, run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, enter the URL and add the Authorization header.

**Cursor**, in `.cursor/mcp.json`:

```json
{"mcpServers": {"twiggy-genie": {"url": "http://localhost:8000/mcp", "headers": {"Authorization": "Bearer YOUR_TOKEN"}}}}
```

**Claude Desktop**, in `claude_desktop_config.json`. Its built-in remote connectors sign in with OAuth, so a fixed bearer token goes through the `mcp-remote` bridge (the bridge is tested; it needs Node.js):

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://localhost:8000/mcp", "--header", "Authorization:${AUTH_HEADER}"],
      "env": {"AUTH_HEADER": "Bearer YOUR_TOKEN"}
    }
  }
}
```

Keep the token in `env` as shown: on Windows, a space inside `args` can be split.

**Claude Code**:

```bash
claude mcp add --transport http twiggy-genie http://localhost:8000/mcp --header "Authorization: Bearer YOUR_TOKEN"
```

With Docker the address is `http://localhost:8080/mcp`. For a public host, add its name to `MCP_ALLOWED_HOSTS`.

## Tools

Ids are the dataset's own: `R001` for restaurants, `D0001` for dishes.

| Tool | Main inputs | Returns |
|---|---|---|
| `search_restaurants` | `query`, `cuisine`, `max_price`, `max_total`, `max_eta_minutes`, `spice`, `min_rating`, `pure_veg_only`, `sort` | Open restaurants, each with up to four suitable dishes |
| `get_menu` | `restaurant_id`, `category`, `include_unsafe` | Dishes with price, diet, spice and allergens |
| `add_to_cart` | `dish_id`, `quantity`, `mode`, `replace_cart`, `budget`, `options` | Cart |
| `view_cart` | none | Cart with server totals |
| `preview_order` | none | Final bill and `confirmation_id` (10 minutes) |
| `place_order` | `confirmation_id`, `approve_over_budget`, `acknowledge_high_value` | Order |
| `track_order` | `order_id` (default: latest) | Status and simulated progress |
| `cancel_order` | `order_id`, `reason` | Cancelled order |

`search_restaurants`, `get_menu` and `add_to_cart` also take `diet` and `exclude_allergens`. They can only tighten the customer's saved profile, and `add_to_cart` keeps them on the cart so preview and placement enforce them too.

There are exactly eight tools, so `add_to_cart` also edits: `mode: "set"` makes the quantity exact, and `"set"` with `0` removes the dish.

Failures return a tool error starting with a code, such as `ALLERGEN_VIOLATION: Mirchi ka Salan contains peanuts.` Full list: [API.md](API.md#error-codes).

## What the server can and can't guarantee

The server proves that an order matches a preview the same user received, unchanged and unexpired, and passes every safety rule. It cannot see whether a person said yes inside someone else's chat app. That is why `place_order` is marked destructive, which lets clients ask first, and why its description requires approval. Inside this project's own chat, approval is enforced in code.
