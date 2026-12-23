$ErrorActionPreference = 'Stop'
function Check-Result($r) {
    if ($r.errcode) { throw "WeChat errcode=$($r.errcode) errmsg=$($r.errmsg -replace '(?i)(access_token=)[^ &]+','[redacted]')" }
}
function Read-WeChat($method, $suffix='') {
    $r = Invoke-RestMethod -TimeoutSec 15 -Uri ("https://api.weixin.qq.com/wxaapi/newtmpl/" + $method + "?access_token=" + $token + $suffix)
    Check-Result $r
    return $r.data
}
try {
    $appid = Read-Host 'Test AppID'
    $secure = Read-Host 'New test AppSecret (hidden input)' -AsSecureString
    $cred = [pscredential]::new('test',$secure)
    $body = @{grant_type='client_credential';appid=$appid.Trim();secret=$cred.GetNetworkCredential().Password} | ConvertTo-Json
    $stage = 'stable_token'
    $r = Invoke-RestMethod -TimeoutSec 15 -Method Post -ContentType 'application/json' -Uri 'https://api.weixin.qq.com/cgi-bin/stable_token' -Body $body
    Check-Result $r
    $token = $r.access_token
    if (!$token) {throw 'No access token returned'}
    $stage = 'gettemplate'
    $owned = @(Read-WeChat 'gettemplate' | Where-Object {$_})
    Write-Host "Owned templates: $($owned.Count)"
    $owned | Select-Object title,priTmplId,type | Format-List
    $stage = 'getcategory'
    $cats = @(Read-WeChat 'getcategory' | Where-Object {$_})
    Write-Host "Categories: $($cats.Count)"
    foreach ($c in $cats) {
        Write-Host "Category $($c.id): $($c.name)"
        $stage = 'getpubtemplatetitles'
        $titles = @(Read-WeChat 'getpubtemplatetitles' ("&ids="+[int]$c.id+"&start=0&limit=10") | Where-Object {$_})
        $titles | Select-Object tid,title,type | Format-Table -AutoSize
    }
} catch {
    if ($_.Exception.Message -like 'WeChat errcode=*') { Write-Host "$stage : $($_.Exception.Message)" }
    else { Write-Host "$stage : request failed; check network, HTTPS and PowerShell version." }
} finally {
    Remove-Variable body,cred,secure,token,r -ErrorAction SilentlyContinue
}
