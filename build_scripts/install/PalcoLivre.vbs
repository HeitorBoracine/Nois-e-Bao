' Palco Livre: abre o programa sem janela de terminal.
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
cmd = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & dir & "\launch.ps1"""
For Each arg In WScript.Arguments
    cmd = cmd & " " & arg
Next
CreateObject("WScript.Shell").Run cmd, 0, False
