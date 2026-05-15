#!/bin/bash
playwright install chromium
playwright install-deps chromium
python bot.py
