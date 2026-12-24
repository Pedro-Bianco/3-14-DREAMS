# The `pi` command: sends a request to the open PI dreams (Smart PI) and shows its work in the terminal.
#   pi "acha o bug do app.py e corrige"   the current folder is the project
#   pi parar | pi desfazer | pi estado
# Talks to the app through its local bridge (127.0.0.1 and the token in %LOCALAPPDATA%\PIDreams\smart\bridge.json).
# Windows PowerShell 5.1 compatible; no other dependency. Saved with a BOM: 5.1 reads a file without one as ANSI.

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Net.Http

$info = Join-Path $env:LOCALAPPDATA "PIDreams\smart\bridge.json"
if (-not (Test-Path $info)) {
    Write-Host "O PI dreams não está aberto. Abra o app e tente de novo." -ForegroundColor Yellow
    exit 1
}
$bridge = Get-Content $info -Raw -Encoding UTF8 | ConvertFrom-Json
$base = "http://127.0.0.1:$($bridge.porta)"
$client = New-Object System.Net.Http.HttpClient
$client.Timeout = [System.Threading.Timeout]::InfiniteTimeSpan
$client.DefaultRequestHeaders.Add("Authorization", "Bearer $($bridge.token)")

function Send-Post($path, $body) {
    $json = ($body | ConvertTo-Json -Compress)
    $content = New-Object System.Net.Http.StringContent($json, [System.Text.Encoding]::UTF8, "application/json")
    try {
        $response = $client.PostAsync("$base$path", $content).Result
    } catch {
        Write-Host "Não consegui falar com o PI dreams: ele foi fechado?" -ForegroundColor Yellow
        exit 1
    }
    $text = $response.Content.ReadAsStringAsync().Result
    return @{ ok = $response.IsSuccessStatusCode; body = ($text | ConvertFrom-Json) }
}

$words = @($args)
if ($words.Count -eq 0) {
    Write-Host 'Uso: pi "seu pedido"   |   pi parar   |   pi desfazer   |   pi estado'
    exit 0
}
switch ($words[0]) {
    "parar"    { $null = Send-Post "/parar" @{}; Write-Host "Pedido parado."; exit 0 }
    "desfazer" {
        $r = Send-Post "/desfazer" @{}
        if ($r.body.ok) { Write-Host "Pedido desfeito: os arquivos voltaram como eram." -ForegroundColor Green }
        else { Write-Host "Não há pedido para desfazer." -ForegroundColor Yellow }
        exit 0
    }
    "estado"   {
        $state = $client.GetStringAsync("$base/estado").Result | ConvertFrom-Json
        Write-Host "Projeto: $($state.pasta)   Smart aberto: $($state.aberto)   Trabalhando: $($state.ocupado)"
        exit 0
    }
}

$request = ($words -join " ")
$marks = @{ pesquisa = "⌕"; leitura = "≡"; lista = "▤"; script = "▶"; ferramenta = "⚙"; restauracao = "⛨";
            desfeito = "↺"; aviso = "!"; erro = "✕" }

# Listen first, then ask: no event is lost between the two.
$stream = $client.GetAsync("$base/eventos", [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).Result
$reader = New-Object System.IO.StreamReader($stream.Content.ReadAsStreamAsync().Result, [System.Text.Encoding]::UTF8)
$sent = Send-Post "/pedido" @{ texto = $request; pasta = (Get-Location).Path }
if (-not $sent.ok) { Write-Host $sent.body.erro -ForegroundColor Yellow; exit 1 }
Write-Host "π Smart PI · $((Get-Location).Path)" -ForegroundColor Cyan

$kind = ""; $spoken = @(); $card = $false
while ($null -ne ($line = $reader.ReadLine())) {
    if ($line.StartsWith("event: ")) { $kind = $line.Substring(7); continue }
    if (-not $line.StartsWith("data: ")) { continue }
    $data = $line.Substring(6) | ConvertFrom-Json
    $time = (Get-Date).ToString("HH:mm:ss")
    switch ($kind) {
        "smart_activity" {
            $mark = $marks[$data.tipo]; if (-not $mark) { $mark = "·" }
            $color = if ($data.tipo -in @("erro")) { "Red" } elseif ($data.tipo -in @("aviso", "desfeito")) { "Yellow" } else { "Gray" }
            $label = @{ pesquisa = "Pesquisou "; leitura = "Leu "; lista = "Olhou "; ferramenta = "Usou " }[$data.tipo]
            Write-Host "$time  $mark  $label$($data.texto)" -ForegroundColor $color
        }
        "smart_plan" {
            Write-Host "$time  Plano:" -ForegroundColor Cyan
            foreach ($step in $data) {
                $m = @{ pendente = "○"; andamento = "◉"; feito = "✓"; falhou = "✕" }[$step.estado]
                Write-Host "          $m $($step.texto)" -ForegroundColor $(if ($step.estado -eq "feito") { "Green" } else { "Gray" })
            }
        }
        "file_written" {
            if ($data.editado) { Write-Host "$time  ✎  Editou $($data.nome) (-$($data.menos) +$($data.mais))" -ForegroundColor Green }
            else { Write-Host "$time  ✚  Criou $($data.nome) ($($data.linhas) linhas)" -ForegroundColor Green }
        }
        "code_output" { foreach ($l in ($data -split "`n")) { if ($l.Trim()) { Write-Host "          $l" -ForegroundColor DarkGray } } }
        "code_result" {
            if ($data.ok) { Write-Host "$time  ✓  Script terminou em $([math]::Round($data.segundos, 1)) s" -ForegroundColor Green }
            else { Write-Host "$time  ✕  O script deu erro" -ForegroundColor Red }
        }
        "smart_card" { Write-Host ""; Write-Host $data; $card = $true }
        "agent_chunk" { $spoken += $data }
        "agent_end" {
            if (-not $card -and $spoken.Count) { Write-Host ""; Write-Host ($spoken -join " ") }
            exit 0
        }
    }
}
