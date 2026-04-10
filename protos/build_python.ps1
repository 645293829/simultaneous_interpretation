<#
.SYNOPSIS
PowerShell 版本的 Protobuf 和 gRPC 代码生成脚本

.DESCRIPTION
用于在 Windows 系统上生成 Python 的 Protobuf 和 gRPC 代码
#>

# 1. 检查依赖
try {
    python -c "import grpc_tools.protoc" | Out-Null
} catch {
    Write-Host "错误: 未安装 grpcio-tools" -ForegroundColor Red
    Write-Host "请运行: pip install grpcio-tools" -ForegroundColor Yellow
    exit 1
}

# 2. 设置路径
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$projectRoot = Split-Path -Parent $scriptDir
$outputDir = Join-Path $projectRoot "python_protogen"

# 3. 创建输出目录
Write-Host "将在项目根目录创建输出目录: $outputDir" -ForegroundColor Green
if (-not (Test-Path $outputDir)) {
    New-Item -ItemType Directory -Path $outputDir | Out-Null
}

# 4. 生成 Python 代码
Write-Host "生成 Python 代码到: $outputDir" -ForegroundColor Green

python -m grpc_tools.protoc `
  --proto_path="$scriptDir" `
  --python_out="$outputDir" `
  --grpc_python_out="$outputDir" `
  "$scriptDir\common\events.proto" `
  "$scriptDir\common\rpcmeta.proto" `
  "$scriptDir\products\understanding\base\au_base.proto" `
  "$scriptDir\products\understanding\ast\ast_service.proto"

if ($LASTEXITCODE -ne 0) {
    Write-Host "代码生成失败" -ForegroundColor Red
    exit 1
}

# 5. 修复导入路径
Write-Host "修复导入路径..." -ForegroundColor Green
Get-ChildItem -Path $outputDir -Filter "*.py" -Recurse | ForEach-Object {
    $content = Get-Content $_.FullName
    $content = $content -replace '^from common', 'from python_protogen.common'
    $content = $content -replace '^from products', 'from python_protogen.products'
    $content | Set-Content $_.FullName
}

# 6. 创建 __init__.py 文件
Write-Host "创建包初始化文件..." -ForegroundColor Green
Get-ChildItem -Path $outputDir -Directory -Recurse | ForEach-Object {
    $initFile = Join-Path $_.FullName "__init__.py"
    if (-not (Test-Path $initFile)) {
        New-Item -ItemType File -Path $initFile | Out-Null
    }
}

Write-Host "✅ Python protobuf 和 gRPC 代码生成完成" -ForegroundColor Green
Write-Host "输出目录: $outputDir" -ForegroundColor Green
