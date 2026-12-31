# Execute the production PowerShell parser, matching and send observation offline.
# View is replaced with local objects; no window, process or network is accessed.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$sourcePath = Join-Path $PSScriptRoot '../src/session_relay/windows_ui.ps1'
$sourceText = [System.IO.File]::ReadAllText($sourcePath)
$tokens = $null
$parseErrors = $null
$tree = [System.Management.Automation.Language.Parser]::ParseInput($sourceText, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count -ne 0) { throw 'Production bridge does not parse.' }
foreach ($statement in $tree.EndBlock.Statements) {
    if ($statement -is [System.Management.Automation.Language.FunctionDefinitionAst]) {
        . ([scriptblock]::Create($statement.Extent.Text))
    }
}

function NewComposer([int[]]$runtimeId, [string]$value) {
    $element = [pscustomobject]@{
        RuntimeId = $runtimeId; Value = $value
        Parent = $script:panel
        Current = [pscustomobject]@{ Name = 'Work with Codex'; IsOffscreen = $false; ClassName = ''; ControlType = [System.Windows.Automation.ControlType]::Edit
            BoundingRectangle = [pscustomobject]@{ Width = 400 } }
    }
    $element | Add-Member ScriptMethod GetRuntimeId { return $this.RuntimeId }
    $element | Add-Member ScriptMethod GetCurrentPattern {
        return [pscustomobject]@{ Current = [pscustomobject]@{ Value = $this.Value } }
    }
    return $element
}
function Start-Sleep { param([int]$Milliseconds) }
function View($observedRuntimeId = $null, [bool]$allowReplacement = $false) {
    $composer = SelectComposer $script:candidates $observedRuntimeId $allowReplacement
    return @{ root = $script:root; composer = $composer; settings = $script:actualSettings; footer = @($script:sendButton); process_id = 1 }
}
function ParentElement($element) { return $element.Parent }
function AssertTrue([bool]$condition, [string]$message) {
    if (-not $condition) { throw $message }
    $script:checks++
}

$script:checks = 0
foreach ($name in @('Codex','ChatGPT')) {
    $app = [pscustomobject]@{ ProcessName=$name; MainWindowHandle=1; MainModule=[pscustomobject]@{
        FileVersionInfo=[pscustomobject]@{ ProductName='Codex' } } }
    AssertTrue (IsCodexProduct $app) 'Valid Codex product was rejected.'
    $app.MainModule.FileVersionInfo.ProductName='ChatGPT'
    AssertTrue (-not (IsCodexProduct $app)) 'A non-Codex product was accepted.'
}
$script:invokeCount = 0
$script:panel = NewComposer @(50, 60) ''
$script:panel.Current.ControlType = [System.Windows.Automation.ControlType]::Group
$script:transcript = NewComposer @(60, 70) ''
$script:transcript.Current.ControlType = [System.Windows.Automation.ControlType]::Group
$script:transcript.Current.ClassName = 'scroll thread-scroll-container other'
$script:transcript | Add-Member NoteProperty Texts @()
$script:transcript | Add-Member ScriptMethod FindAll {
    param($scope, $condition)
    if ($scope -ne [System.Windows.Automation.TreeScope]::Children -or
        $condition.Value -ne [System.Windows.Automation.ControlType]::Text.Id) { throw 'Unexpected transcript query' }
    return $this.Texts
}
$script:root = NewComposer @(7, 8, 9) ''
$script:root | Add-Member NoteProperty Groups @($script:transcript)
$script:root | Add-Member NoteProperty Texts @()
$script:root | Add-Member ScriptMethod FindAll {
    param($scope, $condition)
    if ($scope -ne [System.Windows.Automation.TreeScope]::Descendants) { throw 'Unexpected root query' }
    if ($condition.Value -eq [System.Windows.Automation.ControlType]::Group.Id) { return $this.Groups }
    if ($condition.Value -eq [System.Windows.Automation.ControlType]::Text.Id) { return $this.Texts }
    throw 'Unexpected root condition'
}
function SetMessage([string]$text) {
    $message = NewComposer @(80, 90) ''
    $message.Current.Name = $text
    $message.Current.ControlType = [System.Windows.Automation.ControlType]::Text
    $script:root.Texts = @($message)
    $script:transcript.Texts = @($message)
}
$script:actualSettings = @{ model = @('Example', 'High'); permissions = @('Default'); other_controls = @() }
$requestData = @{ action = 'send'; prompt = ('Pinned local fixture；交接代际=' + ('a' * 32) + '；'); process_id = 1; settings = $script:actualSettings
    labels = @{ composer = @('Work with Codex'); send = @('Send') } }
$script:original = NewComposer @(1, 2, 3) $requestData.prompt
$script:candidates = @($script:original)
$script:sendButton = [pscustomobject]@{ Current = [pscustomobject]@{ Name = 'Send'; IsEnabled = $true } }
$script:sendButton | Add-Member ScriptMethod GetCurrentPattern { return $this }
$script:sendButton | Add-Member ScriptMethod Invoke {
    $script:invokeCount++
    $script:original.Value = ''
}
$entry = @($tree.EndBlock.Statements | Where-Object { $_ -is [System.Management.Automation.Language.TryStatementAst] })
if ($entry.Count -ne 1) { throw 'Production entry point is ambiguous.' }
$previousInput = [Console]::In
try {
    [Console]::SetIn([System.IO.StringReader]::new(($requestData | ConvertTo-Json -Depth 6 -Compress)))
    $result = (. ([scriptblock]::Create($entry[0].Extent.Text))) | ConvertFrom-Json
} finally { [Console]::SetIn($previousInput) }
AssertTrue ($result.status -ceq 'sent-observed' -and $script:invokeCount -eq 1) 'Cleared composer was not observed after exactly one Send invocation.'
AssertTrue (-not (ComposerMatches $script:original $null)) 'Pre-send matching accepted an empty composer.'

$before = @{ composer_runtime_id = @(1, 2, 3); window_runtime_id = @(7, 8, 9); pinned_prompt_absent = $true }
$script:original.Value = '   '
AssertTrue (ObserveSend $before) 'Whitespace-only cleared composer was rejected.'
$script:original.Value = 'Another draft'
AssertTrue (-not (ObserveSend $before)) 'Nonempty composer was incorrectly confirmed.'
AssertTrue ($script:sendObservation -ceq 'COMPOSER_NOT_CLEARED') 'Nonempty composer diagnostic was lost.'
$script:original.Value = ''
$script:candidates = @((NewComposer @(9, 9, 9) ''))
AssertTrue (-not (ObserveSend $before)) 'A replacement composer was incorrectly confirmed.'
AssertTrue ($script:sendObservation -ceq 'PINNED_MESSAGE_NOT_CONFIRMED') 'Missing independent message evidence diagnostic was lost.'
$script:candidates = @($script:original)
$script:actualSettings = @{ model = @('Different'); permissions = @('Default'); other_controls = @() }
AssertTrue (-not (ObserveSend $before)) 'Changed settings were incorrectly confirmed.'
AssertTrue ($script:sendObservation -ceq 'SESSION_SETTINGS_MISMATCH') 'Settings mismatch diagnostic was lost.'
$script:actualSettings = $request.settings
$script:original.Current.IsOffscreen = $true
AssertTrue (-not (ObserveSend $before)) 'A hidden composer was incorrectly confirmed.'
AssertTrue ($script:sendObservation -ceq 'COMPOSER_HIDDEN_OR_UNAVAILABLE') 'Hidden composer diagnostic was lost.'
$script:original.Current.IsOffscreen = $false
$script:original.Current.Name = 'Unexpected label'
AssertTrue (-not (ObserveSend $before)) 'A relabelled composer was incorrectly confirmed.'
AssertTrue ($script:sendObservation -ceq 'COMPOSER_LABEL_CHANGED') 'Relabelled composer diagnostic was lost.'
$script:original.Current.Name = 'Work with Codex'
$script:original.RuntimeId = @()
AssertTrue (-not (ObserveSend $before)) 'An unknown composer identity was incorrectly confirmed.'
AssertTrue ($script:sendObservation -ceq 'COMPOSER_ID_CHANGED_OR_UNREADABLE') 'Unreadable composer identity diagnostic was lost.'
$script:original.RuntimeId = @(1, 2, 3)
$script:candidates = @($script:original, (NewComposer @(1, 2, 3) ''))
AssertTrue (-not (ObserveSend $before)) 'Ambiguous composer identities were incorrectly confirmed.'
$script:candidates = @($script:original)
$script:original | Add-Member -Force ScriptMethod GetCurrentPattern { throw 'Private control content' }
AssertTrue (-not (ObserveSend $before)) 'An unreadable composer was incorrectly confirmed.'
AssertTrue ($script:sendObservation -ceq 'UI_OBSERVATION_UNAVAILABLE') 'Unexpected observation exception was not redacted.'

# A fresh wrapper with the same identity remains valid after the old object expires.
$script:original = NewComposer @(1, 2, 3) $requestData.prompt
$script:candidates = @($script:original)
$script:sendButton | Add-Member -Force ScriptMethod Invoke {
    $script:invokeCount++
    $script:original | Add-Member -Force ScriptMethod GetRuntimeId { throw 'Expired original object' }
    $script:candidates = @((NewComposer @(1, 2, 3) ''))
}
try {
    [Console]::SetIn([System.IO.StringReader]::new(($requestData | ConvertTo-Json -Depth 6 -Compress)))
    $result = (. ([scriptblock]::Create($entry[0].Extent.Text))) | ConvertFrom-Json
} finally { [Console]::SetIn($previousInput) }
AssertTrue ($result.status -ceq 'sent-observed' -and $script:invokeCount -eq 2) 'Captured identity was not preserved after the original object expired.'
AssertTrue (-not (RuntimeIdMatches $script:original @(1, 2, 3))) 'Expired original object fixture did not expire.'

# A missing identity must stop the real entry point before invoking Send.
$script:candidates = @((NewComposer @() $requestData.prompt))
$missingEntry = $entry[0].Extent.Text.Replace('    exit 1', '    return')
try {
    [Console]::SetIn([System.IO.StringReader]::new(($requestData | ConvertTo-Json -Depth 6 -Compress)))
    $result = (. ([scriptblock]::Create($missingEntry))) | ConvertFrom-Json
} finally { [Console]::SetIn($previousInput) }
AssertTrue ($result.error -ceq 'COMPOSER_ID_UNAVAILABLE' -and $script:invokeCount -eq 2) 'Missing pre-send identity did not block Send.'

# Exercise the production transcript selector, including panel association.
$script:candidates = @((NewComposer @(9, 9, 9) ''))
SetMessage $request.prompt
AssertTrue (RenderedPromptMatches (View $before.composer_runtime_id $true)) 'Exact fixed prompt in associated transcript was not recognized.'
AssertTrue (ObserveSend $before) 'A rebuilt composer with independent message evidence was rejected.'
AssertTrue ($script:sendConfirmation -ceq 'rendered-pinned-prompt') 'Independent confirmation category was lost.'
$before.pinned_prompt_absent = $false
AssertTrue (-not (ObserveSend $before)) 'A preexisting prompt was incorrectly accepted as new delivery.'
$before.pinned_prompt_absent = $true
$script:root.RuntimeId = @(99)
AssertTrue (-not (ObserveSend $before)) 'A different window was incorrectly accepted.'
AssertTrue ($script:sendObservation -ceq 'DESKTOP_WINDOW_CHANGED_OR_UNREADABLE') 'Changed window diagnostic was lost.'
$script:root.RuntimeId = @(7, 8, 9)
$script:candidates[0].Value = 'New draft'
AssertTrue (-not (ObserveSend $before)) 'A nonempty rebuilt composer was accepted.'
$script:candidates[0].Value = ''
SetMessage ($request.prompt.Substring(1))
AssertTrue (-not (ObserveSend $before)) 'A partial prompt was accepted.'
SetMessage $request.prompt
$script:transcript.Texts[0].Current.IsOffscreen = $true
AssertTrue (-not (ObserveSend $before)) 'A hidden message was accepted.'
$script:transcript.Texts[0].Current.IsOffscreen = $false
$message = $script:transcript.Texts[0]
$script:transcript.Texts = @($message, $message)
AssertTrue (-not (ObserveSend $before)) 'Duplicate exact messages were accepted.'
$script:transcript.Texts = @($message)
$script:transcript.Current.ClassName = 'sidebar'
AssertTrue (-not (ObserveSend $before)) 'Sidebar text was accepted as a delivered message.'
$script:transcript.Current.ClassName = 'thread-scroll-container'
$script:root.Groups = @($script:transcript, $script:transcript)
AssertTrue (-not (ObserveSend $before)) 'Ambiguous transcripts were accepted.'
$script:root.Groups = @($script:transcript)
$script:candidates[0].Parent = $null
AssertTrue (-not (ObserveSend $before)) 'A transcript in a different panel was accepted.'
$script:candidates[0].Parent = $script:panel
$script:panel.Current.ControlType = [System.Windows.Automation.ControlType]::Document
AssertTrue (-not (ObserveSend $before)) 'A broad document ancestor was accepted as the conversation panel.'
$script:panel.Current.ControlType = [System.Windows.Automation.ControlType]::Group
$script:panel.RuntimeId = @()
AssertTrue (-not (ObserveSend $before)) 'An unreadable panel identity was accepted.'
$script:panel.RuntimeId = @(50, 60)
$savedPrompt = $request.prompt
$request.prompt = 'Uncorrelated plain prompt'
SetMessage $request.prompt
AssertTrue (-not (ObserveSend $before)) 'A replacement without a unique generation was accepted.'
$request.prompt = $savedPrompt
SetMessage $request.prompt
$script:actualSettings = @{ model = @('Different'); permissions = @('Default'); other_controls = @() }
AssertTrue (-not (ObserveSend $before)) 'Message evidence bypassed visible settings verification.'
$script:actualSettings = $request.settings

# Run the actual Send entry point: absence is sampled before Invoke, then UI remounts.
$script:root.Texts = @()
$script:transcript.Texts = @()
$script:candidates = @((NewComposer @(1, 2, 3) $requestData.prompt))
$script:sendButton | Add-Member -Force ScriptMethod Invoke {
    $script:invokeCount++
    $script:candidates = @((NewComposer @(9, 9, 9) ''))
    SetMessage $request.prompt
}
try {
    [Console]::SetIn([System.IO.StringReader]::new(($requestData | ConvertTo-Json -Depth 6 -Compress)))
    $result = (. ([scriptblock]::Create($entry[0].Extent.Text))) | ConvertFrom-Json
} finally { [Console]::SetIn($previousInput) }
AssertTrue ($result.status -ceq 'sent-observed' -and $result.send_confirmation -ceq 'rendered-pinned-prompt' -and $script:invokeCount -eq 3) 'Production remount confirmation did not invoke exactly once with complete evidence.'
$script:candidates = @((NewComposer @(1, 2, 3) $requestData.prompt))
try {
    [Console]::SetIn([System.IO.StringReader]::new(($requestData | ConvertTo-Json -Depth 6 -Compress)))
    $result = (. ([scriptblock]::Create($entry[0].Extent.Text))) | ConvertFrom-Json
} finally { [Console]::SetIn($previousInput) }
AssertTrue ($result.status -ceq 'send-invoked-unconfirmed' -and $result.send_observation -ceq 'PINNED_MESSAGE_NOT_CONFIRMED' -and $script:invokeCount -eq 4) 'Preexisting message was not rejected by the real entry point.'
$script:candidates = @((NewComposer @(1, 2, 3) $requestData.prompt))
$script:root.RuntimeId = @()
try {
    [Console]::SetIn([System.IO.StringReader]::new(($requestData | ConvertTo-Json -Depth 6 -Compress)))
    $result = (. ([scriptblock]::Create($missingEntry))) | ConvertFrom-Json
} finally { [Console]::SetIn($previousInput) }
AssertTrue ($result.error -ceq 'DESKTOP_WINDOW_ID_UNAVAILABLE' -and $script:invokeCount -eq 4) 'Unreadable pre-send window identity did not block Send.'
$script:root.RuntimeId = @(7, 8, 9)

# An input's own accessible Text is not evidence of an already sent message.
$script:candidates = @((NewComposer @(1, 2, 3) $requestData.prompt))
SetMessage $requestData.prompt
$echo = $script:root.Texts[0]
$echo.Parent = $script:candidates[0]
$script:transcript.Texts = @()
AssertTrue (PinnedPromptAbsent (View)) 'The current composer text echo was mistaken for a delivered message.'
$outside = NewComposer @(101, 102) ''
$outside.Current.Name = $requestData.prompt
$outside.Current.ControlType = [System.Windows.Automation.ControlType]::Text
$script:root.Texts = @($echo, $outside)
AssertTrue (-not (PinnedPromptAbsent (View))) 'Composer echo concealed an external exact message.'
$script:root.Texts = @($echo)
$echo.Parent = $null
AssertTrue (-not (PinnedPromptAbsent (View))) 'An unproven text ancestor was ignored.'
$echo.Parent = $script:candidates[0]
$script:candidates[0].RuntimeId = @()
AssertTrue (-not (PinnedPromptAbsent (View))) 'An unreadable composer identity was ignored.'
$script:candidates[0].RuntimeId = @(1, 2, 3)
$echo | Add-Member -Force ScriptMethod GetRuntimeId { throw 'Not needed for ancestry' }
AssertTrue (PinnedPromptAbsent (View)) 'Text identity was required despite a proven composer ancestor.'
$echo.Parent = $script:panel
$script:panel | Add-Member -Force ScriptMethod GetRuntimeId { throw 'Private unreadable ancestor' }
AssertTrue (-not (PinnedPromptAbsent (View))) 'An unreadable ancestor was ignored.'
$script:panel | Add-Member -Force ScriptMethod GetRuntimeId { return $this.RuntimeId }

# Exercise Send with the pre-send echo, then a rebuilt composer and real message.
$script:root.Texts = @($echo)
$echo.Parent = $script:candidates[0]
$script:transcript.Texts = @()
try {
    [Console]::SetIn([System.IO.StringReader]::new(($requestData | ConvertTo-Json -Depth 6 -Compress)))
    $result = (. ([scriptblock]::Create($entry[0].Extent.Text))) | ConvertFrom-Json
} finally { [Console]::SetIn($previousInput) }
AssertTrue ($result.status -ceq 'sent-observed' -and $result.send_confirmation -ceq 'rendered-pinned-prompt' -and $script:invokeCount -eq 5) 'Composer text echo prevented independent post-send confirmation.'
Write-Output ("Production PowerShell offline checks passed: {0}. No Desktop access or message dispatch." -f $script:checks)
