import QtQuick

QtObject {
    id: api
    property string baseUrl: "http://localhost:8090"

    function request(method, path, payload, onOk, onErr) {
        var xhr = new XMLHttpRequest()
        var url = baseUrl.replace(/\/+$/, "") + path
        xhr.open(method, url, true)
        if (payload !== null && payload !== undefined) {
            xhr.setRequestHeader("Content-Type", "application/json")
        }
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE) return
            if (xhr.status >= 200 && xhr.status < 300) {
                try {
                    var parsed = xhr.responseText ? JSON.parse(xhr.responseText) : ({})
                    if (onOk) onOk(parsed)
                } catch (e) {
                    if (onErr) onErr("Parse error: " + e)
                }
            } else {
                var errMsg = "HTTP " + xhr.status
                try {
                    var j = JSON.parse(xhr.responseText)
                    if (j && j.detail) errMsg = j.detail
                } catch (e2) {}
                if (onErr) onErr(errMsg)
            }
        }
        xhr.send(payload !== null && payload !== undefined ? JSON.stringify(payload) : null)
    }

    function getJson(path, onOk, onErr) { request("GET", path, null, onOk, onErr) }
    function postJson(path, payload, onOk, onErr) { request("POST", path, payload, onOk, onErr) }
    function patchJson(path, payload, onOk, onErr) { request("PATCH", path, payload, onOk, onErr) }
    function delJson(path, onOk, onErr) { request("DELETE", path, null, onOk, onErr) }
}
