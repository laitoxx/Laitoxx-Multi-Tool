local ltx = require("ltx")
local provider = require("lib.provider")
local report = require("lib.report")

return function(query, options)
    local target = tostring(query or ""):match("^%s*(.-)%s*$")
    if target == "" then return nil, "Please enter an IP address or domain name." end
    ltx.log("Looking up: " .. target)
    local data, err = provider.lookup(target, ltx.config("language", "en"))
    if not data then return nil, err end
    return report.format(data, target)
end
