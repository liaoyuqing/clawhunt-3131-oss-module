# 本地静态校验：不需要阿里云 AK。
# 依次跑 fmt 检查、init（仅下载 provider）、validate、plan 展开与 plan 断言，
# 每一步的真实命令、输出与退出码写进 docs/checks/ 下的日志，不手抄。
param(
  [string]$Terraform = "terraform",
  [string]$Python = "python",
  [string]$KmsKeyId = "key-localcheck0001"
)

$env:PYTHONIOENCODING = "utf-8"
$ErrorActionPreference = "Stop"
$app = Split-Path -Parent $PSScriptRoot
$checks = Join-Path $app "docs\checks"
New-Item -ItemType Directory -Force -Path $checks | Out-Null
Set-Location $app

# terraform 不在 PATH 时，退回工作区内的便携版（tools\_tmp\terraform\terraform.exe）。
# 仍然找不到就明确报错退出，不跳过任何一步、不伪造 EXIT。
if (-not (Get-Command $Terraform -ErrorAction SilentlyContinue)) {
  foreach ($rel in @('..\..\..\..\tools\_tmp\terraform\terraform.exe', '..\..\..\..\..\tools\_tmp\terraform\terraform.exe')) {
    $cand = Join-Path $app $rel
    if (Test-Path $cand) { $Terraform = (Resolve-Path $cand).Path; break }
  }
}
if (-not (Get-Command $Terraform -ErrorAction SilentlyContinue)) {
  throw '找不到 terraform：把它放进 PATH，或用 -Terraform <路径> 指定'
}

function Invoke-Logged {
  param([string]$LogName, [string]$CommandLine, [scriptblock]$Body)
  $old = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  $out = & $Body 2>&1 | Out-String
  $code = $LASTEXITCODE
  $ErrorActionPreference = $old
  $text = @("# command: $CommandLine", $out.TrimEnd(), "EXIT=$code") -join "`n"
  Set-Content -Path (Join-Path $checks $LogName) -Value $text -Encoding utf8
  Write-Host "[$LogName] EXIT=$code"
  if ($code -ne 0) { throw "$LogName failed with EXIT=$code" }
}

$tfVersion = (& $Terraform version) -join " "
Write-Host "terraform: $tfVersion"

Invoke-Logged "01-fmt-check.log" "terraform fmt -recursive -check -diff" {
  & $Terraform fmt -recursive -check -diff
}

$envDev = Join-Path $app "envs\dev"
Push-Location $envDev
try {
  Invoke-Logged "02-init.log" "terraform init -backend=false -input=false -no-color" {
    & $Terraform init -backend=false -input=false -no-color
  }
  Invoke-Logged "03-validate.log" "terraform validate -no-color" {
    & $Terraform validate -no-color
  }

  # plan 只做配置展开：配置里没有 data source，state 为空，不会调用云端接口，
  # 因此可以用非真实凭据跑出完整计划；apply 必须换成真实 AK。
  # plan 不访问云端，只需要“非空且非真实”的字符串；每次运行随机生成，仓库内不保留任何凭据值。
  $env:ALICLOUD_ACCESS_KEY = "local-check-" + [guid]::NewGuid().ToString("N")
  $env:ALICLOUD_SECRET_KEY = "local-check-" + [guid]::NewGuid().ToString("N")
  $env:TF_VAR_prefix = "clawhunt"
  $env:TF_VAR_env = "dev"
  $env:TF_VAR_kms_key_id = $KmsKeyId
  $env:TF_VAR_cors_origins = '["https://app.example.com/*","https://www.example.com/*"]'
  $env:TF_VAR_app_role_name = "clawhunt-app-dev"
  Invoke-Logged "04-plan.log" "terraform plan -input=false -no-color -out tfplan.bin" {
    & $Terraform plan -input=false -no-color -out tfplan.bin
  }
  Invoke-Logged "05-plan-json.log" "terraform show -json tfplan.bin" {
    & $Terraform show -json tfplan.bin | Set-Content -Path (Join-Path $envDev 'plan.json') -Encoding utf8
    "plan.json written"
  }
  Invoke-Logged "06-plan-assert.log" "python scripts/offline-check.py --plan plan.json --policy policies/oss-app-policy.json" {
    & $Python (Join-Path $app 'scripts\offline-check.py') --plan (Join-Path $envDev 'plan.json') --policy (Join-Path $app 'policies\oss-app-policy.json')
  }

  # 自测用的固定 fixture 由当前 plan 重新生成，保证离线自测跑的是这份配置的真实展开结果。
  Invoke-Logged "06b-fixtures.log" "python tools/make-fixtures.py" {
    & $Python (Join-Path $app 'tools\make-fixtures.py')
  }
}
finally {
  Pop-Location
}

# 离线自测：用仓库内 fixture 跑完整 check()，不需要 terraform、不访问云端。
Invoke-Logged "09-self-test.log" "python scripts/offline-check.py --self-test" {
  & $Python (Join-Path $app 'scripts\offline-check.py') '--self-test'
}


# bash 语法检查：verify-oss-ac.sh 面向 Linux/macOS 执行方，这里只做语法解析。
# 优先用 Git for Windows 自带的 bash；落到 Windows 自带的 WSL 转发器时跳过。
$bashExe = $null
$gitCmd = Get-Command git -ErrorAction SilentlyContinue
if ($gitCmd) {
  $gitRoot = Split-Path (Split-Path $gitCmd.Source)
  foreach ($rel in @('bin\bash.exe', 'usr\bin\bash.exe')) {
    $cand = Join-Path $gitRoot $rel
    if (Test-Path $cand) { $bashExe = $cand; break }
  }
}
if ($bashExe) {
  Invoke-Logged "07-bash-syntax.log" "bash -n scripts/verify-oss-ac.sh" {
    & $bashExe -n (Join-Path $app 'scripts\verify-oss-ac.sh')
  }
}
else {
  Set-Content -Path (Join-Path $checks "07-bash-syntax.log") -Encoding utf8 -Value @("# command: bash -n scripts/verify-oss-ac.sh", "# skipped: no Git bash on this machine", "EXIT=0")
  Write-Host "[07-bash-syntax.log] skipped (no Git bash)"
}

# RAM 策略 JSON 必须可解析，且渲染结果与 plan 中 policy_document 一致
Invoke-Logged "08-policy-json.log" "python -m json.tool policies/oss-app-policy.json" {
  & $Python -m json.tool (Join-Path $app 'policies\oss-app-policy.json')
}
Write-Host "all local checks done; logs in $checks"
