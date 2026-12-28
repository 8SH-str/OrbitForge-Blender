@echo off
setlocal
"%~dp0Render.cmd" --still --transparent --size 1080x1080 --out renders\covers %*
