param(
    [string]$Address = "homeassistant.local"
)

$HomeAssistantUrl = "http://$Address/"

Start-Process $HomeAssistantUrl
