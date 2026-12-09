$env:Path += ";C:\Program Files\Git\cmd"
Set-Location "C:\Users\BalaBK\Downloads\ishan_workflow_python_app"
git add .
$ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
git commit -m "Auto update $ts"
git push -u origin main
