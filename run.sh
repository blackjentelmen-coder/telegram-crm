#!/usr/bin/env bash
set -e
git pull
export GHOSTCORE_HTTPS=1
export GHOSTCORE_BOT_TOKEN="9226557522:AAGEakr0wNjzaPmhtlvb_gE_krAmC3ilKII"
exec uvicorn main:app --host 127.0.0.1 --port 8000
