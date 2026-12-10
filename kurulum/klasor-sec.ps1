# Terazi: program ve veri klasörü seçimi (admin gerekmez, sisteme bir şey kurmaz)
Add-Type -AssemblyName System.Windows.Forms
$kok = Split-Path -Parent $PSScriptRoot
$ayarYolu = Join-Path $kok 'terazi-yerel.json'
$ayar = @{}
if (Test-Path $ayarYolu) {
  $o = Get-Content $ayarYolu -Raw -Encoding UTF8 | ConvertFrom-Json
  $o.psobject.Properties | ForEach-Object { $ayar[$_.Name] = $_.Value }
}
$mevcut = if ($ayar.veri_klasoru) { $ayar.veri_klasoru } else { Join-Path $kok 'veri' }
Write-Host "Su anki veri klasoru: $mevcut"

$d = New-Object System.Windows.Forms.FolderBrowserDialog
$d.Description = 'Terazi VERI klasorunu secin (SEC verisi ~35 GB yer kaplar; SSD onerilir)'
$d.SelectedPath = $mevcut
if ($d.ShowDialog() -eq 'OK') {
  $ayar.veri_klasoru = $d.SelectedPath
  ($ayar | ConvertTo-Json) | Set-Content -Path $ayarYolu -Encoding UTF8
  Write-Host "Veri klasoru ayarlandi: $($d.SelectedPath)"
  Write-Host "Not: eski veri tasinmadi. Tasimak icin Terazi kapaliyken eski klasoru yenisine kopyalayin."
}

$cevap = [System.Windows.Forms.MessageBox]::Show('Program klasorunu de baska bir yere tasimak ister misiniz? (python, program, kurulum, gizli ve .bat dosyalari kopyalanir)', 'Terazi', 'YesNo')
if ($cevap -eq 'Yes') {
  $p = New-Object System.Windows.Forms.FolderBrowserDialog
  $p.Description = 'Terazi PROGRAM klasorunu secin'
  if ($p.ShowDialog() -eq 'OK') {
    $hedef = $p.SelectedPath
    foreach ($k in 'python','program','kurulum','gizli','docs') {
      if (Test-Path (Join-Path $kok $k)) { robocopy (Join-Path $kok $k) (Join-Path $hedef $k) /E /NFL /NDL /NJH /NJS | Out-Null }
    }
    Get-ChildItem $kok -File | Where-Object { $_.Extension -in '.bat','.json','.md' -or $_.Name -eq '.gitignore' } | Copy-Item -Destination $hedef -Force
    if (-not $ayar.veri_klasoru) {
      $ayar.veri_klasoru = Join-Path $kok 'veri'
      ($ayar | ConvertTo-Json) | Set-Content -Path (Join-Path $hedef 'terazi-yerel.json') -Encoding UTF8
    }
    Write-Host "Program kopyalandi: $hedef . Yeni yerden baslatici .bat ile calistirin; eski klasoru elle silebilirsiniz."
  }
}
