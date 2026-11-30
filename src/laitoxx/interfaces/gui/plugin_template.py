import re


def _literal(value):
    return '"' + "".join("\\" + char if char in '\\"' else f"\\{ord(char):03d}" if ord(char) < 32 else char for char in str(value)) + '"'


def generate_plugin_template(plugin_name, plugin_type, author, description, target_os):
    plugin_id = re.sub(r"[^a-zA-Z0-9_]", "_", plugin_name).lower()
    function = {"processor": "process", "formatter": "format", "passive_scanner": "scan"}.get(plugin_type, "search")
    metadata = {"id": plugin_id, "name": plugin_name, "description": description,
                "author": author, "version": "1.0", "type": plugin_type}
    fields = ",\n".join("    " + key + " = " + _literal(value) for key, value in metadata.items())
    alias = f"\nplugin.search = plugin.{function}\n" if function != "search" else ""
    platforms = ", ".join(_literal(name.lower()) for name in target_os)
    return f'''local plugin = {{
{fields},
    config_schema = {{}},
}}

function plugin.{function}(query, options)
    local supported = {{ {platforms} }}
    local platform = host:get_platform():lower()
    if platform == "darwin" then platform = "macos" end
    local allowed = #supported == 0
    for _, name in ipairs(supported) do
        if name == platform then allowed = true end
    end
    if not allowed then return nil, "Unsupported operating system" end
    if not query or query == "" then return nil, "Input cannot be empty" end
    return query
end
{alias}
return plugin
'''
