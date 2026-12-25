<#
Builds the Teams team, its SharePoint site and the lists. Safe to run again: everything is looked up
by name before it is created.

  ./setup/site_setup.ps1           build, then check
  ./setup/site_setup.ps1 -Verify   only check: one line per item, OK or WRONG

Needs: PnP.PowerShell 2.12.0 and the sign-in made with "python tools/signin.py login".
All tenant values come from the private .env, none are in this file.
#>
param([switch]$Verify)
$ErrorActionPreference = 'Stop'
$env:PNPPOWERSHELL_UPDATECHECK = 'Off'
Import-Module PnP.PowerShell -RequiredVersion 2.12.0
$repo = Split-Path $PSScriptRoot
$folder = "$env:LOCALAPPDATA\customer-enquiry-demo"

# ---------------------------------------------------------------- settings and sign-in
function Read-Settings { $s = @{}; Get-Content "$folder\.env" | Where-Object { $_ -match '^[A-Z_]+=.' } | ForEach-Object { $k, $v = $_ -split '=', 2; $s[$k] = $v.Trim() }; $s }
function Save-Setting([string]$Key, [string]$Value) {
    $lines = @(Get-Content "$folder\.env" | Where-Object { $_ -notmatch "^$Key=" }) + "$Key=$Value"
    Set-Content -Path "$folder\.env" -Value $lines -Encoding utf8NoBOM
}
function Get-Token([string]$Name) {
    Push-Location $repo
    try { $t = & "$folder\.venv\Scripts\python.exe" -c "from tools.signin import token; print(token('$Name'))" } finally { Pop-Location }
    if (-not $t) { throw 'No sign-in. Run: python tools/signin.py login' }
    $t
}
$settings = Read-Settings
$siteUrl = $settings.SITE_URL
$adminUrl = "https://$(([uri]$siteUrl).Host -replace '^([^.]+)\.', '$1-admin.')"
$admin = Connect-PnPOnline -Url $adminUrl -AccessToken (Get-Token 'sharepoint-admin') -ReturnConnection
if ("$(Get-PnPTenantId -Connection $admin)" -ne $settings.TENANT_ID) { throw 'Signed in to the wrong tenant. Nothing was changed.' }
$graphHeaders = @{ Authorization = "Bearer $(Get-Token 'graph')" }
function Invoke-Graph([string]$Method, [string]$Path, $Body) {
    $request = @{ Method = $Method; Uri = "https://graph.microsoft.com/v1.0$Path"; Headers = $graphHeaders; ContentType = 'application/json; charset=utf-8' }
    if ($Body) { $request.Body = [Text.Encoding]::UTF8.GetBytes(($Body | ConvertTo-Json -Depth 10)) }
    Invoke-RestMethod @request
}

# ---------------------------------------------------------------- what must be there
$teamName = 'Customer Enquiries (Demo)'
$alias = ([uri]$siteUrl).Segments[-1]
$channelName = 'Enquiry updates'
$stages = 'New', 'Proposal sent', 'Confirmed', 'Closed'
$choices = @{
    CEEventType = 'Lunch', 'Dinner', 'Reception', 'Wedding', 'Conference', 'Other'
    CELanguage  = 'English', 'Spanish', 'Other'
    CEStage     = $stages
    CELastFrom  = 'Customer', 'Us'
    CEDirection = 'In', 'Out'
    CEStatus    = 'New', 'Processing', 'Done', 'Ignored', 'Needs checking', 'Failed'
    CEType      = 'enquiry', 'details', 'proposal', 'confirmation', 'decline', 'other'
    CEMatchedBy = 'Thread', 'Reference', 'Address', 'Person', 'New enquiry'
    CEDecision  = 'Create new enquiry', 'Apply to the chosen enquiry', 'Ignore'
}
$text = "RichText='FALSE' NumLines='4'"
$when = "Format='DateTime'"
$flowOnly = "ShowInNewForm='FALSE' ShowInEditForm='FALSE' ShowInDisplayForm='FALSE'"
$unique = "Indexed='TRUE' EnforceUniqueValues='TRUE' MaxLength='255'"
$lists = [ordered]@{   # list -> column = title, type, attributes
    'Enquiries' = [ordered]@{
        CECustomer = 'Customer', 'Text'; CEEmail = 'Email', 'Text', "Indexed='TRUE'"; CEPhone = 'Phone', 'Text'
        CEEventType = 'Event type', 'Choice'; CEEventDate = 'Event date', 'DateTime', "Format='DateOnly'"; CEGuests = 'Guests', 'Number', "Decimals='0' Min='0'"
        CELocation = 'Location', 'Text'; CERequests = 'Special requests', 'Note', $text; CEBudget = 'Budget', 'Text'; CELanguage = 'Language', 'Choice'
        CEMissing = 'Missing details', 'Text'; CEStage = 'Stage', 'Choice', "Indexed='TRUE'"; CEOwner = 'Owner', 'User', "UserSelectionMode='PeopleOnly'"
        CEReceived = 'Received', 'DateTime', $when; CEProposalSent = 'Proposal sent on', 'DateTime', $when; CEConfirmed = 'Confirmed on', 'DateTime', $when
        CELastEmail = 'Last email', 'DateTime', $when; CELastFrom = 'Last email from', 'Choice'
        CECheck = 'Needs checking', 'Boolean'; CEReason = 'Reason', 'Text'
        CESource = 'Source message', 'Text', "$unique $flowOnly"; CEApplied = 'Applied emails', 'Note', "$text $flowOnly"
    }
    'Email log' = [ordered]@{
        CEMessageId = 'Message ID', 'Text', $unique; CEDirection = 'Direction', 'Choice'; CEFrom = 'From', 'Text'; CETo = 'To', 'Note', $text
        CEReceived = 'Received', 'DateTime', "$when Indexed='TRUE'"; CEAttachment = 'Has attachment', 'Boolean'; CEText = 'Text', 'Note', $text
        CEConversation = 'Conversation ID', 'Text', "Indexed='TRUE'"; CEStatus = 'Status', 'Choice', "Indexed='TRUE'"; CEAttempts = 'Attempts', 'Number', "Decimals='0'"
        CEType = 'Email type', 'Choice'; CEAnswer = 'AI answer', 'Note', $text; CEMatchedBy = 'Matched by', 'Choice'
        CEEnquiry = 'Enquiry', 'Lookup'; CEDecision = 'Decision', 'Choice'; CENote = 'Note', 'Note', $text
    }
    'Settings' = [ordered]@{ CEValue = 'Value', 'Note', $text; CEHelp = 'What it does', 'Note', $text }
}
$urls = @{ 'Enquiries' = 'Lists/Enquiries'; 'Email log' = 'Lists/EmailLog'; 'Settings' = 'Lists/Settings' }
$defaults = @{ CEStage = 'New'; CEStatus = 'New'; CECheck = '0'; CEAttachment = '0'; CEAttempts = '0' }
$rows = [ordered]@{
    'Default owner'               = $settings.TEAM_MEMBER_UPN, 'Email address of the person who gets new enquiries.'
    'Reminder after working days' = '1', 'An enquiry nobody has answered for this many working days is in the daily reminder.'
    'Staff addresses'             = (($settings.TEAM_MEMBER_UPN, $settings.TEAM_LEAD_UPN, $settings.OWNER_UPN) -join '; '), 'Our own people, separated by semicolons. Their emails to the mailbox always wait for a person.'
    'Subjects to ignore'          = 'Automatic reply:; Respuesta automática:; Out of office:; Undeliverable:', 'Emails whose subject starts like this are logged but not read, separated by semicolons.'
}
function Get-Condition([string]$Field, [string]$Operator, [string]$Value, [string]$Type = 'Choice') { "<$Operator><FieldRef Name='$Field'/><Value Type='$Type'>$Value</Value></$Operator>" }
$newest = "<OrderBy><FieldRef Name='{0}' Ascending='FALSE'/></OrderBy>"
$enquiryColumns = 'LinkTitle', 'CECustomer', 'CEEventType', 'CEEventDate', 'CEGuests', 'CEStage', 'CEOwner', 'CELastEmail', 'CELastFrom', 'CEMissing', 'CECheck'
$logColumns = 'LinkTitle', 'CEDirection', 'CEFrom', 'CEReceived', 'CEStatus', 'CEType', 'CEMatchedBy', 'CEEnquiry'
$views = @(   # list, view, columns, query, default
    , @('Enquiries', 'Open enquiries', $enquiryColumns, "<Where>$(Get-Condition CEStage Neq Closed)</Where>$($newest -f 'CELastEmail')", $true)
    , @('Enquiries', 'Needs checking', ($enquiryColumns + 'CEReason'), "<Where>$(Get-Condition CECheck Eq 1 Boolean)</Where>$($newest -f 'CELastEmail')", $false)
    , @('Enquiries', 'Waiting for us', $enquiryColumns, "<Where><And>$(Get-Condition CEStage Eq New)$(Get-Condition CELastFrom Eq Customer)</And></Where><OrderBy><FieldRef Name='CELastEmail'/></OrderBy>", $false)
    , @('Enquiries', 'Confirmed', ($enquiryColumns + 'CEConfirmed'), "<Where>$(Get-Condition CEStage Eq Confirmed)</Where>$($newest -f 'CEConfirmed')", $false)
    , @('Enquiries', 'All', $enquiryColumns, ($newest -f 'ID'), $false)
    , @('Email log', 'All', $logColumns, ($newest -f 'CEReceived'), $true)
    , @('Email log', 'Needs checking', @('LinkTitle', 'CEFrom', 'CENote', 'CEText', 'CEType', 'CEEnquiry', 'CEDecision', 'CEReceived'), "<Where>$(Get-Condition CEStatus Eq 'Needs checking')</Where><OrderBy><FieldRef Name='CEReceived'/></OrderBy>", $false)
    , @('Email log', 'Failed', ($logColumns + 'CENote'), "<Where>$(Get-Condition CEStatus Eq Failed)</Where>$($newest -f 'CEReceived')", $false)
)

# ---------------------------------------------------------------- build
function Write-Step([string]$Text) { Write-Host "  $Text" }
function Find-Group { (Invoke-Graph GET "/groups?`$filter=mailNickname eq '$alias'&`$select=id,displayName,visibility").value | Select-Object -First 1 }
function Wait-For([string]$What, [scriptblock]$Try) {
    foreach ($n in 1..30) { try { $r = & $Try; if ($r) { return $r } } catch { }; Start-Sleep 5 }
    throw "$What was not ready in time. Run the script again."
}
function Connect-Site { $script:site = Connect-PnPOnline -Url $siteUrl -AccessToken (Get-Token 'sharepoint') -ReturnConnection }

function Build-Team {
    Write-Host 'Team'
    $group = Find-Group
    if (-not $group) {
        $user = { param($upn) "https://graph.microsoft.com/v1.0/users/$((Invoke-Graph GET "/users/$upn`?`$select=id").id)" }
        $owner = & $user $settings.OWNER_UPN
        $group = Invoke-Graph POST '/groups' @{
            displayName = $teamName; mailNickname = $alias; description = 'Demo with made-up data'; visibility = 'Private'
            groupTypes = @('Unified'); mailEnabled = $true; securityEnabled = $false
            resourceBehaviorOptions = @('WelcomeEmailDisabled', 'HideGroupInOutlook')
            'owners@odata.bind' = @($owner)
            'members@odata.bind' = @($owner, (& $user $settings.TEAM_MEMBER_UPN), (& $user $settings.TEAM_LEAD_UPN))
        }
        Write-Step 'group created'
    }
    $address = Wait-For 'The site' { (Invoke-Graph GET "/groups/$($group.id)/sites/root?`$select=webUrl").webUrl }
    if ($address -ne $siteUrl) { throw "The site has another address than planned. Stopped." }
    $null = Wait-For 'The team' {
        try { Invoke-Graph GET "/teams/$($group.id)?`$select=id" } catch { $null = Invoke-Graph PUT "/groups/$($group.id)/team" @{ memberSettings = @{ allowCreateUpdateChannels = $false } } }
    }
    $channel = Wait-For 'The channel' {
        $found = (Invoke-Graph GET "/teams/$($group.id)/channels").value | Where-Object displayName -eq $channelName
        if ($found) { $found } else { Invoke-Graph POST "/teams/$($group.id)/channels" @{ displayName = $channelName; description = 'Daily reminder and alerts'; membershipType = 'standard' } }
    }
    Save-Setting 'TEAM_ID' $group.id; Save-Setting 'CHANNEL_ID' $channel.id
}

function Build-Lists {
    foreach ($name in $lists.Keys) {
        Write-Host $name
        if (-not (Get-PnPList -Connection $site | Where-Object Title -eq $name)) {
            New-PnPList -Title $name -Url $urls[$name] -Template GenericList -OnQuickLaunch -Connection $site | Out-Null; Write-Step 'list created'
        }
        Set-PnPList -Identity $name -EnableAttachments $false -EnableVersioning $true -Connection $site | Out-Null
        $have = (Get-PnPField -List $name -Connection $site).InternalName
        foreach ($column in $lists[$name].Keys | Where-Object { $_ -notin $have }) {
            $title, $type, $more = $lists[$name][$column]
            $inner = ''
            if ($choices[$column]) { $inner += '<CHOICES>' + (($choices[$column] | ForEach-Object { "<CHOICE>$_</CHOICE>" }) -join '') + '</CHOICES>' }
            if ($defaults.ContainsKey($column)) { $inner = "<Default>$($defaults[$column])</Default>$inner" }
            if ($type -eq 'Lookup') { $more = "List='{$((Get-PnPList -Identity 'Enquiries' -Connection $site).Id)}' ShowField='Title'" }
            Add-PnPFieldFromXml -Connection $site -List $name -FieldXml "<Field Type='$type' ID='{$([guid]::NewGuid())}' Name='$column' StaticName='$column' DisplayName='$title' $more>$inner</Field>" | Out-Null
            Write-Step $title
        }
    }
    Set-PnPField -List 'Enquiries' -Identity 'Title' -Values @{ Title = 'Reference'; Required = $false } -Connection $site | Out-Null
    Set-PnPField -List 'Email log' -Identity 'Title' -Values @{ Title = 'Subject'; Required = $false } -Connection $site | Out-Null
    $have = @((Get-PnPListItem -List 'Settings' -Connection $site).FieldValues.Title)
    foreach ($row in $rows.Keys | Where-Object { $_ -notin $have }) { Add-PnPListItem -List 'Settings' -Values @{ Title = $row; CEValue = $rows[$row][0]; CEHelp = $rows[$row][1] } -Connection $site | Out-Null }
}

function Build-Views {
    Write-Host 'Views'
    foreach ($v in $views) {
        $list, $name, $fields, $query, $default = $v
        if (Get-PnPView -List $list -Connection $site | Where-Object Title -eq $name) { continue }
        $made = Add-PnPView -List $list -Title $name -Fields $fields -Query $query -RowLimit 30 -Paged -Connection $site
        if ($default) { Set-PnPView -List $list -Identity $made.Id -Values @{ DefaultView = $true } -Connection $site | Out-Null }
        Write-Step "$list - $name"
    }
    foreach ($list in 'Enquiries', 'Email log') { Get-PnPView -List $list -Connection $site | Where-Object Title -eq 'All Items' | ForEach-Object { Remove-PnPView -List $list -Identity $_.Id -Force -Connection $site } }
    $view = Get-PnPView -List 'Settings' -Connection $site | Where-Object DefaultView
    Set-PnPView -List 'Settings' -Identity $view.Id -Fields 'LinkTitle', 'CEValue', 'CEHelp' -Connection $site | Out-Null
}

function Build-Page {
    $page = Get-PnPPage -Identity 'EnquiryDesk' -Connection $site -ErrorAction SilentlyContinue
    if ($page -and $page.Controls.Count -eq 2) { return }
    Write-Host 'Home page'
    if ($page) { Remove-PnPPage -Identity 'EnquiryDesk' -Force -Connection $site }  # left half-made by a run that broke
    Add-PnPPage -Name 'EnquiryDesk' -Title 'Tavenbrook Catering: enquiries' -LayoutType Article -Connection $site | Out-Null
    foreach ($part in @(@('Enquiries', 'Open enquiries'), @('Email log', 'Needs checking'))) {
        $list = Get-PnPList -Identity $part[0] -Connection $site
        $view = Get-PnPView -List $part[0] -Connection $site | Where-Object Title -eq $part[1]
        Add-PnPPageSection -Page 'EnquiryDesk' -SectionTemplate OneColumn -Connection $site | Out-Null
        $order = $part[0] -eq 'Enquiries' ? 1 : 2
        $properties = @{
            isDocumentLibrary = $false; selectedListId = "$($list.Id)"; selectedViewId = "$($view.Id)"; listTitle = "$($part[1])$($order -eq 2 ? ': emails waiting for a person' : '')"
            webRelativeListUrl = "/$($urls[$part[0]])"; hideCommandBar = $false }
        foreach ($try in 1..3) {  # the list of page parts sometimes fails to load
            try { Add-PnPPageWebPart -Page 'EnquiryDesk' -DefaultWebPartType List -Section $order -Column 1 -Connection $site -WebPartProperties $properties | Out-Null; break }
            catch { if ($try -eq 3) { throw }; Start-Sleep 5 }
        }
    }
    Set-PnPPage -Identity 'EnquiryDesk' -Publish -Connection $site | Out-Null
    Set-PnPHomePage -RootFolderRelativeUrl 'SitePages/EnquiryDesk.aspx' -Connection $site
}

# ---------------------------------------------------------------- check
function Test-All {
    $script:wrong = 0
    function Show([string]$Item, [bool]$Good) { if (-not $Good) { $script:wrong++ }; Write-Host ('  {0,-6} {1}' -f ($Good ? 'OK' : 'WRONG'), $Item) }
    Write-Host 'Check'
    $group = Find-Group
    Show 'team is private' ($group.visibility -eq 'Private')
    $members = (Invoke-Graph GET "/groups/$($group.id)/members?`$select=userPrincipalName").value.userPrincipalName
    Show 'members: builder, team member, team lead, nobody else' (-not (Compare-Object $members @($settings.OWNER_UPN, $settings.TEAM_MEMBER_UPN, $settings.TEAM_LEAD_UPN)))
    Show "channel $channelName" ([bool]((Invoke-Graph GET "/teams/$($group.id)/channels").value | Where-Object displayName -eq $channelName))
    foreach ($name in $lists.Keys) {
        $fields = Get-PnPField -List $name -Connection $site
        $bad = @(foreach ($column in $lists[$name].Keys) {
            $f = $fields | Where-Object InternalName -eq $column
            if (-not $f -or $f.TypeAsString -ne $lists[$name][$column][1] -or $f.Title -ne $lists[$name][$column][0]) { $column }
            elseif ($choices[$column] -and (Compare-Object $f.Choices $choices[$column] -SyncWindow 0)) { "$column choices" }
            elseif ("$($lists[$name][$column][2])" -match 'EnforceUnique' -and -not $f.EnforceUniqueValues) { "$column unique" }
        })
        Show "$name`: $($lists[$name].Count) columns, choices and unique settings $($bad -join ', ')" (-not $bad)
    }
    foreach ($v in $views) { $x = Get-PnPView -List $v[0] -Connection $site | Where-Object Title -eq $v[1]; Show "view $($v[0]) - $($v[1])" ($x -and $x.DefaultView -eq $v[4]) }
    $values = @((Get-PnPListItem -List 'Settings' -Connection $site).FieldValues)
    Show "$($rows.Count) settings filled in" (@($values | Where-Object { $_.Title -in $rows.Keys -and $_.CEValue }).Count -eq $rows.Count)
    Show 'home page with two lists' ((Get-PnPHomePage -Connection $site) -match 'EnquiryDesk' -and (Get-PnPPage -Identity 'EnquiryDesk' -Connection $site).Controls.Count -eq 2)
    Write-Host ($wrong ? "$wrong WRONG" : 'ALL OK')
}

if (-not $Verify) { Build-Team; Connect-Site; Build-Lists; Build-Views; Build-Page } else { Connect-Site }
Test-All
exit $wrong
