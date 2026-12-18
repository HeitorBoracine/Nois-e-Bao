# Nois e Bao: inicia o programa (chamado por NoisEBao.vbs, sem janela de terminal).
# Atualiza o PATH (para achar o FFmpeg recem-instalado), abre a janela do Nois e Bao
# e encerra o servidor quando essa janela for fechada.
Param([Parameter(ValueFromRemainingArguments = $true)]$Rest)
$AppDir = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$dataDir = Join-Path $AppDir "data"
$env:NOISEBAO_DATA_DIR = $dataDir
$env:Path = (Join-Path $AppDir "tools\ffmpeg") + ";" + (Join-Path $AppDir "tools\deno") + ";" + (Join-Path $AppDir "tools\uv") + ";" + $env:Path
$docs = [Environment]::GetFolderPath("MyDocuments")
$Songs = Join-Path $docs "NoisEBao\musicas"
# Instalacoes de antes do nome novo seguem com a biblioteca na pasta antiga.
$oldSongs = Join-Path $docs "PalcoLivre\musicas"
if ((Test-Path $oldSongs) -and -not (Test-Path $Songs)) { $Songs = $oldSongs }
if (-not (Test-Path $Songs)) { New-Item -ItemType Directory -Path $Songs -Force | Out-Null }

# Ja esta aberto e saudavel (servidor respondendo e janela na tela): nao mexe em nada.
# Com qualquer defeito, encerra tudo do programa e abre do zero, sempre como janela propria.
# "--fresh" (usado depois de uma atualizacao) encerra tudo do programa mesmo saudavel.
. (Join-Path $PSScriptRoot "instance.ps1")
$fresh = $Rest -contains "--fresh"
$Rest = @($Rest | Where-Object { $_ -ne "--fresh" })
if ($fresh) { Stop-ProgramProcesses -Root $AppDir -DataDir $dataDir -Port 5555 }
elseif (Invoke-SingleInstance -Root $AppDir -DataDir $dataDir) { exit 0 }

Set-Location $AppDir
$exe = Join-Path $AppDir ".venv\Scripts\pikaraoke.exe"
if (-not (Test-Path $dataDir)) { New-Item -ItemType Directory -Path $dataDir -Force | Out-Null }
$extra = @()
if ($Rest -notcontains "--window-size" -and $Rest -notcontains "--headless" -and $Rest -notcontains "--hide-splash-screen") {
    $extra += @("--window-size", "1280,720")
}
& $exe -d $Songs --preferred-language pt_BR --quit-on-window-close @extra @Rest *> (Join-Path $dataDir "noisebao.log")
