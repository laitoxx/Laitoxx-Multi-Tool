local plugin = {

    id          = "template",
    name        = "Template Plugin",
    description = "A template for creating Lua plugins.",
    author      = "Your Name",
    version     = "1.0",


    type        = "search",



    config_schema = {
        { key = "api_key",    label = "API Key",     type = "string",  default = "" },
        { key = "max_results", label = "Max Results", type = "number",  default = 10 },
        { key = "verbose",    label = "Verbose Mode", type = "boolean", default = false },
    },
}


function plugin.search(query, options)
    if not query or query == "" then
        return nil, "Query cannot be empty"
    end

    host:print("Searching for: " .. query)


    local api_key = host:get_config("api_key")
    if not api_key or api_key == "" then
        return nil, "API Key is not configured. Please set it in plugin settings."
    end














    return "Template plugin executed successfully for query: " .. query
end


function plugin.process(data, options)
    host:print("Processing data...")

    return data
end


function plugin.format(data, options)
    host:print("Formatting data...")

    return data
end


return plugin
