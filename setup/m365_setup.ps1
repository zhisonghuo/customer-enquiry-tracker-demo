<#
Mailboxes of the demo: the enquiries mailbox, and one shared mailbox per made-up customer, used only to
send test emails. Safe to run again: only missing things are created.

  ./setup/m365_setup.ps1    asks for a sign-in with a code, then builds and prints what is there

All tenant values come from the private .env, none are in this file.
#>
$ErrorActionPreference = 'Stop'
$file = "$env:LOCALAPPDATA\customer-enquiry-demo\.env"
$settings = @{}
Get-Content $file | Where-Object { $_ -match '^[A-Z_]+=.' } | ForEach-Object { $key, $value = $_ -split '=', 2; $settings[$key] = $value.Trim() }
$admin, $domain = $settings.OWNER_UPN -split '@'
$admin = $settings.OWNER_UPN
$team = $settings.TEAM_MEMBER_UPN, $settings.TEAM_LEAD_UPN
$customers = [ordered]@{
    CUSTOMER_EMMA    = @{ Alias = 'emma.clarke';  Name = 'Emma Clarke' }
    CUSTOMER_OAKLINE = @{ Alias = 'james.reed';   Name = 'James Reed (Oakline Ltd)' }
    CUSTOMER_LUCIA   = @{ Alias = 'lucia.moreno'; Name = 'Lucía Moreno' }
}

Connect-ExchangeOnline -Device -ShowBanner:$false
try {
    $here = Get-ConnectionInformation | Where-Object State -eq 'Connected' | Select-Object -First 1
    if ("$($here.TenantID)" -ne $settings.TENANT_ID) { throw 'Signed in to the wrong tenant. Nothing was changed.' }

    function Grant([string]$Mailbox, [string[]]$People) {
        foreach ($person in $People) {
            Add-MailboxPermission -Identity $Mailbox -User $person -AccessRights FullAccess -InheritanceType All -AutoMapping $false -WarningAction SilentlyContinue | Out-Null
            Add-RecipientPermission -Identity $Mailbox -Trustee $person -AccessRights SendAs -Confirm:$false -WarningAction SilentlyContinue | Out-Null
        }
    }
    if (-not (Get-Recipient -Identity $settings.MAILBOX -ErrorAction SilentlyContinue)) {
        $alias = ($settings.MAILBOX -split '@')[0]
        New-Mailbox -Shared -Name 'Customer Enquiries (Demo)' -Alias $alias -PrimarySmtpAddress $settings.MAILBOX | Out-Null
        Write-Host 'created  the enquiries mailbox'
    }
    foreach ($key in $customers.Keys) {
        $c = $customers[$key]; $address = "$($c.Alias)@$domain"
        if (-not (Get-Recipient -Identity $address -ErrorAction SilentlyContinue)) {
            New-Mailbox -Shared -Name $c.Name -DisplayName $c.Name -Alias $c.Alias -PrimarySmtpAddress $address | Out-Null
            Write-Host "created  $($c.Name)"
        }
        $lines = @(Get-Content $file | Where-Object { $_ -notmatch "^$key=" }) + "$key=$address"
        Set-Content -Path $file -Value $lines -Encoding utf8NoBOM
    }
    Start-Sleep 20  # a new mailbox needs a moment before it accepts permissions
    foreach ($key in $customers.Keys) { Grant "$($customers[$key].Alias)@$domain" @($admin) }
    Grant $settings.MAILBOX (@($admin) + $team)
    # Without this, a sent email is only saved in the sender's own mailbox and the flow never sees it.
    Set-Mailbox -Identity $settings.MAILBOX -MessageCopyForSentAsEnabled $true -MessageCopyForSendOnBehalfEnabled $true -WarningAction SilentlyContinue

    foreach ($address in @($settings.MAILBOX) + @($customers.Values | ForEach-Object { "$($_.Alias)@$domain" })) {
        $box = Get-Mailbox -Identity $address
        $read = @(Get-MailboxPermission -Identity $address | Where-Object { $_.AccessRights -contains 'FullAccess' -and $_.User -like '*@*' }).Count
        $send = @(Get-RecipientPermission -Identity $address | Where-Object { $_.AccessRights -contains 'SendAs' -and $_.Trustee -like '*@*' }).Count
        Write-Host ('{0,-28} {1}  can read: {2}  can send as: {3}  keeps sent copies: {4}' -f $box.DisplayName, $box.RecipientTypeDetails, $read, $send, $box.MessageCopyForSentAsEnabled)
    }
    Write-Host 'DONE'
} finally { Disconnect-ExchangeOnline -Confirm:$false }
