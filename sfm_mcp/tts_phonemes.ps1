# Synthesise original dialogue to a WAV with Windows' built-in SAPI voices and record the
# synthesiser's own phoneme timing (PhonemeReached events) to JSON. Windows only.
#   powershell -NoProfile -File tools\tts_phonemes.ps1 -Text "Hello" -Wav out.wav -Json out.json [-Voice "Microsoft Zira Desktop"] [-Rate 0] [-Pitch 0]
param(
  [Parameter(Mandatory)][string]$Text,
  [Parameter(Mandatory)][string]$Wav,
  [Parameter(Mandatory)][string]$Json,
  [string]$Voice = "",
  [int]$Rate = 0,
  [int]$Pitch = 0   # semitone-ish: SSML prosody pitch in percent
)
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
if ($Voice) { $synth.SelectVoice($Voice) }
$synth.Rate = $Rate
$synth.SetOutputToWaveFile($Wav)
$events = New-Object System.Collections.ArrayList
$null = Register-ObjectEvent -InputObject $synth -EventName PhonemeReached -Action {
  $e = $Event.SourceEventArgs
  [void]$events.Add([pscustomobject]@{
    phoneme = $e.Phoneme; start = $e.AudioPosition.TotalSeconds; duration = $e.Duration.TotalSeconds; emphasis = [int]$e.Emphasis })
} -MessageData $events
$voiceName = $synth.Voice.Name
$ssml = "<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='en-US'><prosody pitch='$($Pitch)%'>$([System.Security.SecurityElement]::Escape($Text))</prosody></speak>"
$synth.SpeakSsml($ssml)
$synth.SetOutputToNull()
for ($i = 0; $i -lt 20; $i++) { Start-Sleep -Milliseconds 250; Wait-Event -Timeout 1 | Out-Null }
$out = [pscustomobject]@{ text = $Text; voice = $voiceName; events = @($events) }
$out | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 $Json
