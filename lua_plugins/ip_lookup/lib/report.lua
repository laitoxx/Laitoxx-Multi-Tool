local M = {}

function M.format(data, target)
    return table.concat({
        "IP Lookup Results",
        "IP: " .. (data.query or target),
        "Country: " .. (data.country or "N/A"),
        "Region: " .. (data.regionName or "N/A"),
        "City: " .. (data.city or "N/A"),
        "ZIP: " .. (data.zip or "N/A"),
        "Lat/Lon: " .. tostring(data.lat or "?") .. ", " .. tostring(data.lon or "?"),
        "Timezone: " .. (data.timezone or "N/A"),
        "ISP: " .. (data.isp or "N/A"),
        "Org: " .. (data.org or "N/A"),
        "AS: " .. tostring(data["as"] or "N/A"),
    }, "\n")
end

return M
