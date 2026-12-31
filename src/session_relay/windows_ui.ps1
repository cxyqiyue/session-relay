# Local UI Automation bridge. Request on stdin; bounded JSON diagnostics only.
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

function Normalize([string]$text) { return (($text -replace '\s+', ' ').Trim()) }
function Condition($type) {
    return New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,$type)
}
function Visible($element) {
    return -not $element.Current.IsOffscreen -and $element.Current.BoundingRectangle.Width -gt 0
}
function DescendantText($element) {
    $children = $element.FindAll([System.Windows.Automation.TreeScope]::Descendants,(Condition ([System.Windows.Automation.ControlType]::Text)))
    return @($children | ForEach-Object { Normalize $_.Current.Name } | Where-Object { $_.Length -gt 0 })
}
function RuntimeIdMatches($element, $expectedId) {
    if ($null -eq $expectedId -or $expectedId.Count -eq 0) { return $false }
    try {
        $actualId = @($element.GetRuntimeId())
        return $actualId.Count -gt 0 -and ($actualId -join ',') -ceq ($expectedId -join ',')
    } catch { return $false }
}
function ComposerMatches($element, $observedRuntimeId) {
    if (-not (Visible $element) -or $element.Current.BoundingRectangle.Width -le 200) { return $false }
    if ($null -ne $observedRuntimeId) {
        if ($element.Current.Name -cnotin $request.labels.composer) { return $false }
        return RuntimeIdMatches $element $observedRuntimeId
    }
    if ($request.action -eq 'snapshot') { return $element.Current.Name -cin $request.labels.composer }
    try { return $element.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value.Replace("`r`n","`n") -ceq $request.prompt } catch { return $false }
}
function SelectComposer($edits, $observedRuntimeId, [bool]$allowReplacement = $false) {
    $matches = @($edits | Where-Object { ComposerMatches $_ $observedRuntimeId })
    if ($matches.Count -eq 1) { return $matches[0] }
    if ($matches.Count -eq 0 -and $null -ne $observedRuntimeId) {
        $sameIdentity = @($edits | Where-Object { RuntimeIdMatches $_ $observedRuntimeId })
        if ($sameIdentity.Count -eq 1) {
            if (-not (Visible $sameIdentity[0]) -or $sameIdentity[0].Current.BoundingRectangle.Width -le 200) {
                throw 'COMPOSER_HIDDEN_OR_UNAVAILABLE'
            }
            if ($sameIdentity[0].Current.Name -cnotin $request.labels.composer) { throw 'COMPOSER_LABEL_CHANGED' }
        }
        $labelled = @($edits | Where-Object {
            (Visible $_) -and $_.Current.BoundingRectangle.Width -gt 200 -and $_.Current.Name -cin $request.labels.composer
        })
        if ($labelled.Count -eq 1) {
            if ($allowReplacement -and $sameIdentity.Count -eq 0 -and @($labelled[0].GetRuntimeId()).Count -gt 0) {
                return $labelled[0]
            }
            throw 'COMPOSER_ID_CHANGED_OR_UNREADABLE'
        }
    }
    throw 'COMPOSER_UNAVAILABLE_OR_AMBIGUOUS'
}
function IsCodexProduct($app) {
    if ($app.ProcessName -notin @('ChatGPT','Codex') -or $app.MainWindowHandle -eq 0) { return $false }
    try { return $app.MainModule.FileVersionInfo.ProductName -ceq 'Codex' } catch { return $false }
}
function View($observedRuntimeId = $null, [bool]$allowReplacement = $false) {
    $apps = @(Get-Process | Where-Object { IsCodexProduct $_ })
    if ($apps.Count -ne 1) { throw 'AMBIGUOUS_DESKTOP_WINDOW' }
    if ($request.process_id -and $request.process_id -ne $apps[0].Id) { throw 'DESKTOP_PROCESS_CHANGED' }
    $root = [System.Windows.Automation.AutomationElement]::FromHandle($apps[0].MainWindowHandle)
    $bounds = $root.Current.BoundingRectangle
    $edits = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants,(Condition ([System.Windows.Automation.ControlType]::Edit)))
    $composer = SelectComposer $edits $observedRuntimeId $allowReplacement
    $region = $composer.Current.BoundingRectangle
    $buttons = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants,(Condition ([System.Windows.Automation.ControlType]::Button)))
    $footer = @($buttons | Where-Object {
        $b = $_.Current.BoundingRectangle
        (Visible $_) -and $b.Top -ge $region.Bottom-10 -and $b.Top -le $region.Bottom+100 -and $b.Left -ge $region.Left-30 -and $b.Right -le $region.Right+30
    })
    $permission = @($footer | Where-Object { $_.Current.Name -cin $request.labels.permissions })
    if ($permission.Count -ne 1) { throw 'PERMISSIONS_UNREADABLE' }
    $permissionText = @(DescendantText $permission[0])
    if ($permissionText.Count -eq 0) { throw 'PERMISSIONS_UNREADABLE' }
    $models = @($footer | Where-Object {
        $_.Current.BoundingRectangle.Left -gt $region.Left+$region.Width/2 -and
        $_.Current.BoundingRectangle.Width -gt 40 -and $_.Current.Name -cnotin $request.labels.submit
    })
    if ($models.Count -ne 1) { throw 'MODEL_UNREADABLE_OR_AMBIGUOUS' }
    $modelText = @(DescendantText $models[0])
    if ($modelText.Count -lt 1) { throw 'MODEL_UNREADABLE_OR_AMBIGUOUS' }
    $other = @($footer | Where-Object {
        $_ -ne $permission[0] -and $_ -ne $models[0] -and
        $_.Current.Name -cnotin $request.labels.submit -and $_.Current.Name -cnotin $request.labels.attach
    } | ForEach-Object { Normalize $_.Current.Name } | Sort-Object)
    return @{ root=$root; composer=$composer; footer=$footer; model_button=$models[0]; permission_button=$permission[0];
        process_id=$apps[0].Id; settings=@{ model=@($modelText); permissions=@($permissionText); other_controls=@($other) } }
}
function ComposerValue($view) {
    return $view.composer.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value.Replace("`r`n","`n")
}
function RequirePrompt($view) {
    if ((ComposerValue $view) -cne $request.prompt) { throw 'PINNED_PROMPT_NOT_PRESENT' }
}
function SettingsJson($settings) {
    return ([ordered]@{ model=@($settings.model); permissions=@($settings.permissions); other_controls=@($settings.other_controls) } | ConvertTo-Json -Depth 5 -Compress)
}
function RequireSettings($view) {
    if ((SettingsJson $view.settings) -cne (SettingsJson $request.settings)) { throw 'SESSION_SETTINGS_MISMATCH' }
}
function ParentElement($element) {
    return [System.Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($element)
}
function PinnedPromptAbsent($view) {
    try {
        $composerId = @($view.composer.GetRuntimeId())
        if ($composerId.Count -eq 0) { return $false }
        $texts = $view.root.FindAll([System.Windows.Automation.TreeScope]::Descendants,(Condition ([System.Windows.Automation.ControlType]::Text)))
        foreach ($text in @($texts | Where-Object { (Visible $_) -and $_.Current.Name -ceq $request.prompt })) {
            $ancestor = $text
            $insideComposer = $false
            for ($depth=0; $depth -lt 16; $depth++) {
                $ancestor = ParentElement $ancestor
                if ($null -eq $ancestor) { break }
                if (RuntimeIdMatches $ancestor $composerId) { $insideComposer = $true; break }
            }
            if (-not $insideComposer) { return $false }
        }
        return $true
    } catch { return $false }
}
function RenderedPromptMatches($view) {
    if ([regex]::Matches($request.prompt, '；交接代际=[0-9a-f]{32}；').Count -ne 1) { return $false }
    try {
        $groups = $view.root.FindAll([System.Windows.Automation.TreeScope]::Descendants,(Condition ([System.Windows.Automation.ControlType]::Group)))
        $transcripts = @($groups | Where-Object {
            (Visible $_) -and $_.Current.ClassName -cmatch '(^|\s)thread-scroll-container(\s|$)'
        })
        if ($transcripts.Count -ne 1) { return $false }
        $panel = ParentElement $transcripts[0]
        if ($null -eq $panel -or -not (Visible $panel) -or
            $panel.Current.ControlType -ne [System.Windows.Automation.ControlType]::Group) { return $false }
        $panelId = @($panel.GetRuntimeId())
        if ($panelId.Count -eq 0) { return $false }
        $ancestor = $view.composer
        $associated = $false
        for ($depth=0; $depth -lt 16; $depth++) {
            $ancestor = ParentElement $ancestor
            if ($null -eq $ancestor) { break }
            if (RuntimeIdMatches $ancestor $panelId) { $associated = $true; break }
        }
        if (-not $associated) { return $false }
        $texts = $transcripts[0].FindAll([System.Windows.Automation.TreeScope]::Children,(Condition ([System.Windows.Automation.ControlType]::Text)))
        return @($texts | Where-Object { (Visible $_) -and $_.Current.Name -ceq $request.prompt }).Count -eq 1
    } catch { return $false }
}
function ObserveSend($before) {
    $script:sendObservation = 'COMPOSER_NOT_CLEARED'
    $script:sendConfirmation = $null
    for ($attempt=0; $attempt -lt 15; $attempt++) {
        Start-Sleep -Milliseconds 100
        try {
            $after = View $before.composer_runtime_id $true
            if (-not (RuntimeIdMatches $after.root $before.window_runtime_id)) { throw 'DESKTOP_WINDOW_CHANGED_OR_UNREADABLE' }
            RequireSettings $after
            if ((ComposerValue $after).Trim().Length -eq 0) {
                if (RuntimeIdMatches $after.composer $before.composer_runtime_id) {
                    $script:sendConfirmation = 'original-composer-cleared'
                    return $true
                }
                if ($before.pinned_prompt_absent -eq $true -and (RenderedPromptMatches $after)) {
                    $script:sendConfirmation = 'rendered-pinned-prompt'
                    return $true
                }
                $script:sendObservation = 'PINNED_MESSAGE_NOT_CONFIRMED'
                continue
            }
            $script:sendObservation = 'COMPOSER_NOT_CLEARED'
        } catch {
            $code = $_.Exception.Message
            $script:sendObservation = if ($code -cin @('COMPOSER_UNAVAILABLE_OR_AMBIGUOUS',
                'COMPOSER_ID_CHANGED_OR_UNREADABLE', 'COMPOSER_LABEL_CHANGED', 'COMPOSER_HIDDEN_OR_UNAVAILABLE',
                'SESSION_SETTINGS_MISMATCH', 'DESKTOP_PROCESS_CHANGED', 'AMBIGUOUS_DESKTOP_WINDOW',
                'DESKTOP_WINDOW_CHANGED_OR_UNREADABLE', 'PINNED_MESSAGE_NOT_CONFIRMED',
                'PERMISSIONS_UNREADABLE', 'MODEL_UNREADABLE_OR_AMBIGUOUS')) { $code } else { 'UI_OBSERVATION_UNAVAILABLE' }
        }
    }
    return $false
}
function SelectChoice($root, [string]$label) {
    $names = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty,$label)
    $choices = @($root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$names) | Where-Object {
        (Visible $_) -and $_.Current.ControlType -in @([System.Windows.Automation.ControlType]::MenuItem,[System.Windows.Automation.ControlType]::RadioButton,[System.Windows.Automation.ControlType]::ListItem)
    })
    if ($choices.Count -ne 1) { throw 'SETTING_CHOICE_UNAVAILABLE_OR_AMBIGUOUS' }
    $pattern = $null
    if ($choices[0].TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern,[ref]$pattern)) { $pattern.Select(); return }
    if ($choices[0].TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$pattern)) { $pattern.Invoke(); return }
    throw 'SETTING_CHOICE_NOT_ACTIONABLE'
}
try {
    $raw = [Console]::In.ReadToEnd()
    if ($raw.Length -gt 32768) { throw 'REQUEST_TOO_LARGE' }
    $request = $raw | ConvertFrom-Json
    if ($request.action -notin @('snapshot','inspect','synchronize','send')) { throw 'INVALID_ACTION' }
    $view = View
    if ($request.action -ne 'snapshot') {
        RequirePrompt $view
    }
    if ($request.action -eq 'synchronize') {
        foreach ($field in @('model','permissions')) {
            if (($view.settings[$field] -join "`n") -ceq ($request.settings.$field -join "`n")) { continue }
            $button = if ($field -eq 'model') { $view.model_button } else { $view.permission_button }
            $button.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Expand()
            Start-Sleep -Milliseconds 150
            foreach ($label in @($request.settings.$field)) {
                SelectChoice $view.root $label
            }
            $view = View
            RequirePrompt $view
        }
        RequireSettings $view
    }
    $result = @{ schema=1; status='inspected'; process_id=$view.process_id; settings=$view.settings }
    if ($request.action -eq 'snapshot') { $result.source_has_draft = (ComposerValue $view).Trim().Length -gt 0 }
    if ($request.action -eq 'send') {
        RequireSettings $view
        $send = @($view.footer | Where-Object { $_.Current.Name -cin $request.labels.send -and $_.Current.IsEnabled })
        if ($send.Count -ne 1) { throw 'SEND_CONTROL_UNAVAILABLE_OR_AMBIGUOUS' }
        RequirePrompt $view
        $runtimeId = @($view.composer.GetRuntimeId())
        if ($runtimeId.Count -eq 0) { throw 'COMPOSER_ID_UNAVAILABLE' }
        $view.composer_runtime_id = [int[]]$runtimeId.Clone()
        $windowId = @($view.root.GetRuntimeId())
        if ($windowId.Count -eq 0) { throw 'DESKTOP_WINDOW_ID_UNAVAILABLE' }
        $view.window_runtime_id = [int[]]$windowId.Clone()
        $view.pinned_prompt_absent = PinnedPromptAbsent $view
        RequirePrompt $view
        RequireSettings $view
        $send[0].GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
        $result.status = 'send-invoked-unconfirmed'
        if (ObserveSend $view) { $result.status='sent-observed'; $result.send_confirmation=$script:sendConfirmation }
        else { $result.send_observation = $script:sendObservation }
    }
    $result | ConvertTo-Json -Depth 6 -Compress
} catch {
    $code = $_.Exception.Message
    if ($code -cnotmatch '^[A-Z_]{3,80}$') { $code='UI_OPERATION_UNAVAILABLE_OR_UNCERTAIN' }
    @{ schema=1; status='blocked-or-uncertain'; error=$code } | ConvertTo-Json -Compress
    exit 1
}
