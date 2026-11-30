# Lua plugin projects

The plugin builder creates a project by default. Choose a name, type and supported
operating systems, then use the file selector and Add module action to organize
code. Open `plugin.json` to edit an existing project. Syntax checking compiles all
Lua files without executing them. Saving stages files before replacing them and
publishes the manifest last. Existing single-file `.lua` plugins still work.

## Project layout

```text
lua_plugins/example/
    plugin.json
    main.lua
    lib/
        provider.lua
        report.lua
```

A manifest supplies metadata without executing the plugin during discovery:

```json
{
  "id": "example",
  "name": "Example lookup",
  "version": "1.0.0",
  "type": "search",
  "entry": "main.lua",
  "description": "An example modular lookup",
  "author": "Your name",
  "supported_os": ["Windows", "Linux", "macOS"],
  "config_schema": [
    {"key": "language", "label": "Language", "type": "string", "default": "en"}
  ]
}
```

Only `id` is required. `entry` defaults to `main.lua`, `type` to `search`.
Supported types are `search`, `processor`, `formatter`, `passive_scanner`, and
`utility`. An absent or empty `supported_os` allows every platform. Keep `id`
stable when upgrading: saved configuration is keyed by it. Saved values override
schema defaults. Duplicate IDs are rejected during discovery.

`main.lua` can return a function, receiving `(query, options)`, or a table with
existing hooks such as `search`, `process` or `format`:

```lua
local ltx = require("ltx")
local provider = require("lib.provider")
local report = require("lib.report")

return function(query, options)
    local data, err = provider.lookup(query, ltx.config("language", "en"))
    if not data then return nil, err end
    return report.format(data)
end
```

Each module returns its public API. `require("lib.provider")` resolves
`lib/provider.lua`, then `lib/provider/init.lua`. Modules are cached for one
execution and share its restricted environment. Circular dependencies produce
an explicit error. A plugin returning `nil, error` displays the error; returned
tables are serialized to JSON.

See the working [IP Lookup project](lua_plugins/ip_lookup/plugin.json), with
separate [provider](lua_plugins/ip_lookup/lib/provider.lua) and
[report](lua_plugins/ip_lookup/lib/report.lua) modules. Its ID remains `ip_lookup`,
so existing enabled state and language preferences survive the migration.

## Small SDK

`require("ltx")` exposes `http`, `json`, `log(message, level)` and
`config(key, fallback)`. Individual modules are also available as `ltx.http` and
`ltx.json`.

```lua
local http = require("ltx.http")

local response = http.get("https://example.org/api", {
    params = {query = "example"},
    headers = {Accept = "application/json"},
    timeout = 15,
})
if not response.ok then return nil, response.error end
return response.body
```

HTTP responses contain `ok`, `status`, `body`, `headers`, `url`, and `error`.
Network failures use status `0`; HTTP errors retain their actual status and body.
`http.get_json(url, options)` decodes a successful response and returns
`nil, error` on failure. `http.post` and `http.request(method, url, options)` accept
`json` or `data` in addition to the fields above. Use GET, HEAD, POST, PUT, PATCH,
DELETE or OPTIONS. TLS certificate verification remains enabled.

The existing `host` API remains available for graphs, username checks, JSON,
configuration, encoding, hashing and project files. Legacy `host:http_get` and
`host:http_post` use the same managed transport. Lua HTTP calls and host username
checks use the Plugins routing settings, including redirects. Plugins cannot
supply their own proxy or disable the selected route through HTTP options.

## Boundaries

Project paths and symlinks must stay inside the plugin directory. Lua cannot load
Python attributes, native libraries, OS processes, bytecode, or unrestricted
standard Lua modules. Each run receives private copies of `string`, `table`,
`math` and `utf8`; `string.dump`, `__gc` finalizers and the shared string
metatable are unavailable. Use the explicit host APIs for network and file
access. Treat installed plugins as code you trust; the restricted environment is
not an operating-system sandbox.

Every run has a budget: 600 seconds of wall time, 2 billion Lua instructions,
64 MB of Lua-managed memory, 4 MB of output, 500 HTTP requests with at most 5
redirects each, 5 MB per file read or write and 32 MB written in total. The task
cancel button stops the plugin, and `pcall` rethrows a sandbox stop instead of
swallowing it. Other limits are 128 loaded modules, 2 MB per Lua source, 8 MB
total source, 128 KB per manifest and 2 MB per HTTP response. Legacy metadata
discovery runs in the same environment with a 1 million instruction budget.

HTTP destinations are validated on every redirect hop. Loopback, private,
link-local, multicast and cloud metadata addresses are refused unless the
manifest grants `local_network`. `host:write_file` refuses Lua sources,
executables, scripts and `plugin.json`.

Manifests can declare `permissions`:

```json
"permissions": {"network": ["api.example.org"], "local_network": false, "filesystem": "read"}
```

`network` is `true` (default), `false` or a host allowlist that covers
subdomains. `filesystem` is `write` (default), `read` or `none`. Invalid
permissions reject the manifest; a legacy single-file plugin with invalid
permissions runs without network or file access.

Use [NETWORKING.md](NETWORKING.md) for routing precedence and the limitations of
legacy external-process plugins while a proxy is enabled.
