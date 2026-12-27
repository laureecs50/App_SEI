$ErrorActionPreference = "Stop"

$sourceRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$buildId = [guid]::NewGuid().ToString("N")
$tempRoot = Join-Path ([IO.Path]::GetTempPath()) "app-sei-portatil-$buildId"
$packageRoot = Join-Path $tempRoot "App_SEI"
$outputRoot = Join-Path $sourceRoot "dist"
$archivePath = Join-Path $outputRoot ("App_SEI_portatil_{0}.zip" -f (Get-Date -Format "yyyyMMdd_HHmmss"))

$requiredFiles = @(
    "README.md",
    "requirements.txt",
    "iniciar_app.bat",
    "start_robo.bat",
    ".env.example",
    ".streamlit\config.toml"
)

try {
    New-Item -ItemType Directory -Path $packageRoot -Force | Out-Null

    foreach ($file in $requiredFiles) {
        $sourceFile = Join-Path $sourceRoot $file
        if (-not (Test-Path -LiteralPath $sourceFile -PathType Leaf)) {
            throw "Arquivo obrigatorio nao encontrado: $file"
        }
        $destinationFile = Join-Path $packageRoot $file
        $destinationDirectory = Split-Path -Parent $destinationFile
        New-Item -ItemType Directory -Path $destinationDirectory -Force | Out-Null
        Copy-Item -LiteralPath $sourceFile -Destination $destinationFile
    }

    $pythonFiles = Get-ChildItem -LiteralPath $sourceRoot -File -Filter "*.py" |
        Where-Object { $_.Name -notlike "* - Copia.py" }
    if (-not $pythonFiles) {
        throw "Nenhum modulo Python foi encontrado na pasta do projeto."
    }
    foreach ($file in $pythonFiles) {
        Copy-Item -LiteralPath $file.FullName -Destination $packageRoot
    }

    $imagesPath = Join-Path $sourceRoot "Imagens"
    if (Test-Path -LiteralPath $imagesPath -PathType Container) {
        Copy-Item -LiteralPath $imagesPath -Destination $packageRoot -Recurse
    }

    New-Item -ItemType Directory -Path $outputRoot -Force | Out-Null
    Compress-Archive -Path (Join-Path $packageRoot "*") -DestinationPath $archivePath -CompressionLevel Optimal

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::OpenRead($archivePath)
    try {
        $forbiddenEntries = @(
            $archive.Entries | Where-Object {
                $entryName = $_.FullName.Replace('\', '/')
                $entryName -match '(^|/)(dados|pdfs_processos|templates)(/|$)' -or
                $entryName -match '(^|/)\.streamlit/(secrets\.toml|\.env)$' -or
                $entryName -match '(^|/)\.env$' -or
                $entryName -match '\.(db|sqlite3?|pdf|docx)$'
            }
        )
        if ($forbiddenEntries.Count -gt 0) {
            throw "O pacote contém arquivos locais ou sensíveis: $($forbiddenEntries.FullName -join ', ')"
        }
    }
    finally {
        $archive.Dispose()
    }

    Write-Host "Pacote portatil criado: $archivePath"
    Write-Host "Tema visual incluido; banco de dados, PDFs, modelos e segredos foram excluidos."
}
catch {
    if (Test-Path -LiteralPath $archivePath -PathType Leaf) {
        Remove-Item -LiteralPath $archivePath -Force
    }
    throw
}
finally {
    if (Test-Path -LiteralPath $tempRoot -PathType Container) {
        Remove-Item -LiteralPath $tempRoot -Recurse -Force
    }
}
