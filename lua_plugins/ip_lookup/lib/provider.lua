local http = require("ltx.http")
local M = {}

function M.lookup(target, language)
    local url = "http://ip-api.com/json/" .. host:url_encode(target)
    local data, err = http.get_json(url, {
        timeout = 10,
        params = {
            fields = "status,message,country,regionName,city,zip,lat,lon,timezone,isp,org,as,query",
            lang = language,
        },
    })
    if not data then return nil, err end
    if data.status ~= "success" then return nil, "API error: " .. (data.message or "unknown") end
    return data
end

return M
