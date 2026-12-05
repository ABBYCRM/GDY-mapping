@echo off
rem PC-MAP refresh: re-crawl (read-only: names, sizes, dates), scrub secrets, rebuild search tables, docs and repo trees.
rem Usage: refresh-pc-map.cmd C:\ D:\ [more drives or folders]
rem The old index stays in place if anything fails.
cd /d "%~dp0"
if "%~1"=="" (echo Give at least one drive or folder, for example: refresh-pc-map.cmd C:\ D:\ & exit /b 1)
py tools\pc_crawl.py pc_index_new.sqlite %* || goto :err
rem Optional: merge a remote machine's file list (see tools\pc_merge_slave.py) into pc_index_new.sqlite here.
py tools\pc_scrub.py pc_index_new.sqlite || goto :err
py tools\pc_vectors.py pc_index_new.sqlite || goto :err
move /Y pc_index_new.sqlite pc_index.sqlite >nul
py tools\pc_docs.py pc_index.sqlite "%~dp0." || goto :err
py tools\repo_map.py || goto :err
echo Done.
goto :eof
:err
echo FAILED - the old index was left in place.
exit /b 1
