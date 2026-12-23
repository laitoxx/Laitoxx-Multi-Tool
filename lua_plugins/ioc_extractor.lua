local plugin = {
    id          = "ioc_extractor",
    name        = "Clue Finder",
    description = "Extract indicators of compromise (URLs, domains, IPs, emails, hashes, CVE, wallets, files) from text, including defanged notation.",
    author      = "Laitoxx Community",
    version     = "2.0",
    type        = "processor",

    config_schema = {
        { key = "add_to_graph", label = "Add indicators to graph", type = "boolean", default = false },
    },
}


local SECTIONS = {
    { kind = "url",      title = "URLs" },
    { kind = "domain",   title = "Domains" },
    { kind = "ip",       title = "IP Addresses" },
    { kind = "email",    title = "Email Addresses" },
    { kind = "phone",    title = "Phones" },
    { kind = "hash",     title = "Hashes" },
    { kind = "cve",      title = "CVE Identifiers" },
    { kind = "btc",      title = "Bitcoin Wallets" },
    { kind = "eth",      title = "Ethereum Wallets" },
    { kind = "xno",      title = "Nano (XNO) Wallets" },
    { kind = "file",     title = "File Names" },
    { kind = "jwt",      title = "JWT Tokens" },
    { kind = "username", title = "Usernames" },
}

local HASH_NAMES = { [32] = "MD5", [40] = "SHA1", [64] = "SHA256", [128] = "SHA512" }

local GRAPH_TYPES = {
    url = "URL", domain = "Domain", ip = "IP", email = "Email", phone = "Phone",
    hash = "ThreatIndicator", cve = "Vulnerability", btc = "ThreatIndicator",
    eth = "ThreatIndicator", xno = "ThreatIndicator", file = "Document", jwt = "Document",
    username = "Username",
}


function plugin.search(query, options)
    if not query or query == "" then
        return nil, "Please paste text containing potential IOCs."
    end

    host:print("Extracting IOCs from input text...")

    local entities = host:extract_iocs(query)
    local grouped = {}
    local total = 0
    for _, entity in ipairs(entities or {}) do
        grouped[entity.kind] = grouped[entity.kind] or {}
        table.insert(grouped[entity.kind], entity.value)
        total = total + 1
    end

    local lines = { "=== IOC Extraction Results ===", "" }
    for _, section in ipairs(SECTIONS) do
        local items = grouped[section.kind]
        if items and #items > 0 then
            lines[#lines + 1] = section.title .. " (" .. #items .. "):"
            for _, item in ipairs(items) do
                local suffix = ""
                if section.kind == "hash" then
                    suffix = "  [" .. (HASH_NAMES[#item] or "HASH") .. "]"
                end
                lines[#lines + 1] = "  - " .. item .. suffix
            end
            lines[#lines + 1] = ""
        end
    end

    if total == 0 then
        lines[#lines + 1] = "No indicators found."
    end
    lines[#lines + 1] = "Total IOCs found: " .. total

    if total > 0 and host:get_config("add_to_graph") then
        local graph_id = host:graph_create("IOC extraction", "LR")
        local root = host:graph_add_node(graph_id, "IOC extraction", "Custom")
        for _, entity in ipairs(entities) do
            local node = host:graph_add_node(graph_id, entity.value, GRAPH_TYPES[entity.kind] or "Custom")
            if node then
                host:graph_add_edge(graph_id, root, node, entity.kind)
            end
        end
        local path = host:graph_save(graph_id)
        if path then
            lines[#lines + 1] = "Graph saved: " .. tostring(path)
        end
    end

    return table.concat(lines, "\n")
end


plugin.process = plugin.search

return plugin
