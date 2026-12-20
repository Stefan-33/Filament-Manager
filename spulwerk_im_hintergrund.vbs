' Startet Spulwerk ohne sichtbares Fenster (wird vom Autostart benutzt).
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
sh.CurrentDirectory = fso.GetParentFolderName(WScript.ScriptFullName) & "\app"
sh.Run "pyw server.py", 0, False
