param(
    [string]$Address = "homeassistant.local"
)

$Checks = @(
    @{
        Name = "Home Assistant UI"
        Uri = "http://$Address/"
    },
    @{
        Name = "Home Assistant Observer"
        Uri = "http://$Address`:4357/"
    }
)

foreach($Check in $Checks)
    {
        try
            {
                $Response = Invoke-WebRequest -Uri $Check.Uri -UseBasicParsing -TimeoutSec 10

                [pscustomobject]@{
                    Name = $Check.Name
                    Uri = $Check.Uri
                    Status = "OK"
                    StatusCode = $Response.StatusCode
                }
            }
        catch
            {
                [pscustomobject]@{
                    Name = $Check.Name
                    Uri = $Check.Uri
                    Status = "Failed"
                    StatusCode = $null
                }
            }
    }
