MODULES = {
    "ltx.json": '''
return {
    encode = function(value) return host:json_encode(value) end,
    decode = function(value) return host:json_decode(value) end,
}
''',
    "ltx.http": '''
local json = require("ltx.json")
local M = {}
function M.request(method, url, options)
    return host:http_request(method, url, options or {})
end
function M.get(url, options) return M.request("GET", url, options) end
function M.post(url, options) return M.request("POST", url, options) end
function M.get_json(url, options)
    local response = M.get(url, options)
    if not response.ok then return nil, response.error end
    return json.decode(response.body)
end
return M
''',
    "ltx": '''
return {
    http = require("ltx.http"),
    json = require("ltx.json"),
    log = function(message, level) host:log(message, level or "info") end,
    config = function(key, fallback)
        local value = host:get_config(key)
        if value == nil then return fallback end
        return value
    end,
}
''',
}
