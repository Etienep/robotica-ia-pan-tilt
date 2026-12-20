' Liga a ponte de voz SEM janela (fica escondida, em segundo plano)
Set sh = CreateObject("WScript.Shell")
pasta = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
If CreateObject("Scripting.FileSystemObject").FileExists(pasta & "\ponte_voz.py") = False Then
  pasta = "C:\Users\etien\Documents\Arduino\robotica_ia\pc"
End If
sh.CurrentDirectory = pasta
sh.Run "pythonw """ & pasta & "\ponte_voz.py""", 0, False
