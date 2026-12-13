# Start the V30 pipeline service with HT (hantang) vocabulary profile.
# Same as start_pipeline.ps1 but V30_VOCAB_PROFILE=ht.
$py = "C:\Users\lango\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe"
$script = "F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\service\v30_pipeline_server.py"
$env:V30_PORT = "18080"
$env:V30_BASE_URL = "http://127.0.0.1:9989/v1"
$env:V30_MODEL = "Qwen4-35B-A3B-NVFP4"
$env:V30_WORKERS = "6"
$env:V30_VOCAB_PROFILE = "ht"
Start-Process -FilePath $py -ArgumentList @($script) -WindowStyle Hidden `
  -RedirectStandardOutput "F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\service\service_ht.log" `
  -RedirectStandardError "F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\service\service_ht.err.log"
